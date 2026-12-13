"""Service de maintenance de démonstration, côté serveur.

C'est ici que sont les données simulées (historique, tickets) et surtout les
contrôles : droits d'accès, token d'approbation lié au contenu exact et à
l'utilisateur, et idempotence. Le client MCP n'a aucun moyen de contourner ces
contrôles : il ne fait qu'appeler les outils exposés par le serveur.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Secret de développement seulement. En production il doit venir de l'environnement.
DEV_SECRET = "maintidoc-dev-secret-a-changer"

EQUIPMENT: dict[str, dict[str, Any]] = {
    "P-101": {
        "label": "Panneau de commande P-101",
        "history": [
            {"date": "2026-11-12", "action": "Remplacement du capteur de température", "by": "Karim"},
            {"date": "2026-10-28", "action": "Voyant orange — serrage du connecteur", "by": "Salma"},
            {"date": "2026-09-03", "action": "Contrôle périodique", "by": "Assaad"},
        ],
    },
    "P-102": {
        "label": "Panneau de commande P-102",
        "history": [
            {"date": "2026-11-20", "action": "Contrôle périodique du panneau", "by": "Assaad"},
        ],
    },
    "P-205": {
        "label": "Armoire électrique P-205",
        "history": [
            {"date": "2026-11-20", "action": "Contrôle périodique de l'armoire", "by": "Assaad"},
            {"date": "2026-08-14", "action": "Remplacement fusible F2", "by": "Karim"},
        ],
    },
    "CAP-42B": {
        "label": "Capteur de température CAP-42B",
        "history": [
            {"date": "2026-11-12", "action": "Capteur remplacé après perte de signal", "by": "Karim"},
        ],
    },
}

SEED_TICKETS: list[dict[str, Any]] = [
    {
        "id": "TK-0042",
        "equipment_id": "P-101",
        "title": "Contrôle du voyant orange",
        "description": "Vérifier le connecteur du capteur de température.",
        "status": "ouvert",
        "created_by": "Karim",
    },
    {
        "id": "TK-0051",
        "equipment_id": "P-205",
        "title": "Remplacement fusible F2",
        "description": "Fusible remplacé lors de la visite périodique.",
        "status": "ouvert",
        "created_by": "Karim",
    },
]


class AccessDenied(PermissionError):
    """L'utilisateur n'a pas le droit d'accéder à cet équipement."""


@dataclass
class UserPolicy:
    user_id: str
    role: str = "inconnu"
    equipment: list[str] = field(default_factory=list)
    can_create_tickets: bool = False


def default_policies() -> dict[str, UserPolicy]:
    """Trois identités de démonstration, dont une en lecture seule."""
    all_equipment = list(EQUIPMENT)
    return {
        "tech-demo": UserPolicy("tech-demo", "technicien", all_equipment, True),
        "observateur": UserPolicy("observateur", "observateur", ["P-101"], False),
    }


def load_policies() -> dict[str, UserPolicy]:
    """Surcharge éventuelle via MAINTIDOC_USERS (JSON)."""
    policies = default_policies()
    raw = os.getenv("MAINTIDOC_USERS")
    if not raw:
        return policies
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return policies
    for user, cfg in data.items():
        if not isinstance(cfg, dict):
            continue
        policies[str(user)] = UserPolicy(
            user_id=str(user),
            role=str(cfg.get("role", "technicien")),
            equipment=[str(e) for e in cfg.get("equipment", [])],
            can_create_tickets=bool(cfg.get("can_create_tickets", True)),
        )
    return policies


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _digest(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


class MaintenanceService:
    """Le service que le serveur MCP expose. Aucune action sans contrôle."""

    def __init__(
        self,
        user: str | None = None,
        secret: str | None = None,
        ttl_seconds: int | None = None,
        policies: dict[str, UserPolicy] | None = None,
        store_path: str | Path | None = None,
        persist: bool = True,
    ) -> None:
        self.user = _clean(user or os.getenv("MAINTIDOC_USER", "tech-demo"))
        self.secret = secret or os.getenv("APPROVAL_SECRET", DEV_SECRET)
        try:
            self.ttl = int(ttl_seconds if ttl_seconds is not None else os.getenv("APPROVAL_TTL_SECONDS", "900"))
        except (TypeError, ValueError):
            self.ttl = 900
        self.policies = policies if policies is not None else load_policies()
        default_store = Path(__file__).resolve().parent.parent / "data" / "maintenance_store.json"
        self.store_path = Path(store_path or os.getenv("MAINTIDOC_TICKET_STORE", str(default_store)))
        self.persist = persist
        self._tickets = [dict(t) for t in SEED_TICKETS]
        self._created: dict[str, dict[str, Any]] = {}
        self._token_tickets: dict[str, dict[str, Any]] = {}
        self._used_tokens: set[str] = set()
        self._cancelled: set[str] = set()
        self._load()

    # ------------------------------------------------------------------ persistance
    def _load(self) -> None:
        """Charge l'état des tickets créés (idempotence entre plusieurs processus)."""
        if not self.persist or not self.store_path.exists():
            return
        try:
            data = json.loads(self.store_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        created = data.get("created", {})
        token_tickets = data.get("token_tickets", {})
        if isinstance(created, dict):
            self._created = created
        if isinstance(token_tickets, dict):
            self._token_tickets = token_tickets
        if isinstance(data.get("used_tokens"), list):
            self._used_tokens = set(data["used_tokens"])
        if isinstance(data.get("cancelled"), list):
            self._cancelled = set(data["cancelled"])
        extra = data.get("tickets", [])
        if isinstance(extra, list):
            self._tickets.extend(t for t in extra if isinstance(t, dict))

    def _save(self) -> None:
        if not self.persist:
            return
        try:
            self.store_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "created": self._created,
                "token_tickets": self._token_tickets,
                "used_tokens": sorted(self._used_tokens),
                "cancelled": sorted(self._cancelled),
                "tickets": self._tickets[len(SEED_TICKETS):],
            }
            temp = self.store_path.with_suffix(".json.tmp")
            temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            temp.replace(self.store_path)
        except OSError:
            # Le mode démo reste utilisable même si le disque est en lecture seule.
            pass

    # ------------------------------------------------------------------ droits
    def policy(self, user: str | None = None) -> UserPolicy:
        who = _clean(user or self.user)
        return self.policies.get(who, UserPolicy(who))

    def _require(self, equipment_id: str, *, create: bool = False, user: str | None = None) -> UserPolicy:
        equipment = _clean(equipment_id).upper()
        policy = self.policy(user)
        if equipment not in {e.upper() for e in policy.equipment}:
            raise AccessDenied(
                f"Accès refusé : {policy.user_id} ({policy.role}) n'est pas autorisé sur {equipment or 'cet équipement'}."
            )
        if create and not policy.can_create_tickets:
            raise AccessDenied(f"Accès refusé : {policy.user_id} n'a pas le droit de créer un ticket.")
        return policy

    # ------------------------------------------------------------------ lectures
    def equipment_history(self, equipment_id: str, user: str | None = None) -> dict[str, Any]:
        equipment = _clean(equipment_id).upper()
        try:
            self._require(equipment, user=user)
        except AccessDenied as exc:
            return {"status": "refused", "reason": str(exc), "equipment_id": equipment}
        record = EQUIPMENT.get(equipment, {"label": equipment, "history": []})
        return {
            "status": "ok",
            "equipment_id": equipment,
            "label": record["label"],
            "history": record["history"],
            "user": self.policy(user).user_id,
        }

    def open_tickets(self, equipment_id: str, user: str | None = None) -> dict[str, Any]:
        equipment = _clean(equipment_id).upper()
        try:
            self._require(equipment, user=user)
        except AccessDenied as exc:
            return {"status": "refused", "reason": str(exc), "equipment_id": equipment}
        tickets = [t for t in self._tickets if t["equipment_id"] == equipment and t["status"] == "ouvert"]
        return {"status": "ok", "equipment_id": equipment, "tickets": tickets}

    # ------------------------------------------------------------------ approbation
    def _sign(self, payload: dict[str, Any]) -> str:
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        body = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
        signature = hmac.new(self.secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).hexdigest()
        return f"{body}.{signature}"

    def _verify(self, token: str, user: str) -> tuple[dict[str, Any] | None, str]:
        try:
            body, signature = str(token or "").strip().split(".", 1)
        except ValueError:
            return None, "Token d'approbation invalide."
        expected = hmac.new(self.secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            return None, "Signature du token invalide."
        try:
            padded = body + "=" * (-len(body) % 4)
            payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
        except (ValueError, TypeError):
            return None, "Contenu du token illisible."
        if not isinstance(payload, dict):
            return None, "Contenu du token illisible."
        if payload.get("user") != user:
            return None, "Token lié à un autre utilisateur."
        if float(payload.get("exp", 0)) < time.time():
            return None, "Token d'approbation expiré."
        expected_fingerprint = _digest(
            _clean(str(payload.get("equipment_id"))),
            _clean(str(payload.get("title"))),
            _clean(str(payload.get("description"))),
            user,
            str(payload.get("nonce")),
        )
        if not hmac.compare_digest(str(payload.get("fingerprint")), expected_fingerprint):
            return None, "Le token ne correspond pas au contenu exact du ticket."
        return payload, ""

    def prepare_ticket(
        self,
        equipment_id: str,
        title: str,
        description: str,
        user: str | None = None,
    ) -> dict[str, Any]:
        """Prépare un brouillon et un token signé. Ne crée rien."""
        equipment = _clean(equipment_id).upper()
        title = _clean(title)
        description = _clean(description)
        try:
            self._require(equipment, create=True, user=user)
        except AccessDenied as exc:
            return {"status": "refused", "reason": str(exc)}
        if not title or not description:
            return {"status": "refused", "reason": "Un titre et une description sont nécessaires."}
        who = self.policy(user).user_id
        nonce = uuid.uuid4().hex
        key = _digest(who, equipment, title, description)[:16]
        payload = {
            "user": who,
            "equipment_id": equipment,
            "title": title,
            "description": description,
            "nonce": nonce,
            "iat": int(time.time()),
            "exp": int(time.time()) + self.ttl,
            "fingerprint": _digest(equipment, title, description, who, nonce),
        }
        return {
            "status": "draft",
            "user": who,
            "idempotency_key": key,
            "ticket_id": "TK-" + key[:6].upper(),
            "draft": {"equipment_id": equipment, "title": title, "description": description},
            "approval_token": self._sign(payload),
            "expires_at": payload["exp"],
        }

    def create_ticket(
        self,
        equipment_id: str,
        title: str,
        description: str,
        approval_token: str,
        user: str | None = None,
    ) -> dict[str, Any]:
        """Crée le ticket seulement si le token est valide pour CE contenu et CET utilisateur."""
        equipment = _clean(equipment_id).upper()
        title = _clean(title)
        description = _clean(description)
        who = self.policy(user).user_id
        try:
            self._require(equipment, create=True, user=user)
        except AccessDenied as exc:
            return {"status": "refused", "reason": str(exc)}
        payload, error = self._verify(approval_token, who)
        if error:
            return {"status": "refused", "reason": error}
        assert payload is not None
        if (
            payload["equipment_id"] != equipment
            or payload["title"] != title
            or payload["description"] != description
        ):
            return {"status": "refused", "reason": "Le brouillon a été modifié après approbation."}
        fingerprint = str(payload["fingerprint"])
        if fingerprint in self._used_tokens:
            return self._refuse_used(fingerprint, who)
        if fingerprint in self._cancelled:
            return {"status": "refused", "reason": "Approbation annulée par l'utilisateur."}
        key = _digest(who, equipment, title, description)[:16]
        if key in self._created:
            return {"status": "ok", "ticket": self._created[key], "duplicate": True, "user": who}
        ticket = {
            "id": "TK-" + key[:6].upper(),
            "equipment_id": equipment,
            "title": title,
            "description": description,
            "status": "ouvert",
            "created_by": who,
            "idempotency_key": key,
        }
        self._created[key] = ticket
        self._token_tickets[fingerprint] = ticket
        self._tickets.append(dict(ticket))
        self._used_tokens.add(fingerprint)
        self._save()
        return {"status": "ok", "ticket": ticket, "duplicate": False, "user": who}

    def _refuse_used(self, fingerprint: str, user: str) -> dict[str, Any]:
        ticket = self._token_tickets.get(fingerprint)
        if ticket is not None:
            return {"status": "ok", "ticket": ticket, "duplicate": True, "user": user}
        return {"status": "refused", "reason": "Token déjà utilisé."}

    def cancel_approval(self, approval_token: str, user: str | None = None) -> dict[str, Any]:
        who = self.policy(user).user_id
        payload, error = self._verify(approval_token, who)
        if error:
            return {"status": "refused", "reason": error}
        assert payload is not None
        self._cancelled.add(str(payload["fingerprint"]))
        self._save()
        return {"status": "cancelled", "user": who}
