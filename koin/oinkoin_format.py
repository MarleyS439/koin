"""Leitura, manipulação e exportação no formato de backup do Oinkoin (_obackup.json)."""

from __future__ import annotations

import copy
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .fileio import atomic_write_text
from .i18n import currency_code, local_timezone_name, parse_datetime, tr


def _default_backup_dir() -> Path:
    from PySide6.QtCore import QStandardPaths

    docs = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    return Path(docs or Path.home()) / "Koin Backups"


DEFAULT_BACKUP_DIR = _default_backup_dir()


def argb_str_to_hex(argb: str | None, fallback: str = "#3daee9") -> str:
    """Converte 'A:R:G:B' do Oinkoin para '#RRGGBB' usado no Qt/QML."""
    if not argb or not isinstance(argb, str):
        return fallback
    parts = argb.split(":")
    if len(parts) != 4:
        return fallback
    try:
        _, r, g, b = (max(0, min(255, int(x))) for x in parts)
        return f"#{r:02x}{g:02x}{b:02x}"
    except ValueError:
        return fallback


def hex_to_argb_str(hex_color: str) -> str:
    """Converte '#RRGGBB' para '255:R:G:B' do Oinkoin."""
    s = hex_color.strip().lstrip("#")
    if len(s) == 6:
        try:
            r = int(s[0:2], 16)
            g = int(s[2:4], 16)
            b = int(s[4:6], 16)
            return f"255:{r}:{g}:{b}"
        except ValueError:
            pass
    return "255:61:174:233"


def find_latest_oinkoin_backup(directory: Path | None = None) -> Path | None:
    """Retorna o arquivo *_obackup.json mais recente no diretório informado."""
    target = directory or DEFAULT_BACKUP_DIR
    if not target.is_dir():
        return None
    candidates = sorted(
        target.glob("*_obackup.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return candidates[0] if candidates else None


@dataclass
class ScheduledItem:
    """Agendamento local (compatível com recorrências/futuros do Koink)."""

    id: int
    title: str
    value: float  # negativo = despesa, positivo = receita, negativo = transferência
    next_datetime_ms: int
    wallet_id: int
    category_name: str | None = None
    category_type: int | None = 0  # 0=despesa, 1=receita, None=transferência
    transfer_wallet_id: int | None = None
    frequency: str = "monthly"  # once | weekly | biweekly | monthly | yearly
    description: str = ""
    active: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "value": self.value,
            "next_datetime_ms": self.next_datetime_ms,
            "wallet_id": self.wallet_id,
            "category_name": self.category_name,
            "category_type": self.category_type,
            "transfer_wallet_id": self.transfer_wallet_id,
            "frequency": self.frequency,
            "description": self.description,
            "active": self.active,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "ScheduledItem":
        return cls(
            id=int(raw["id"]),
            title=str(raw.get("title") or ""),
            value=float(raw["value"]),
            next_datetime_ms=int(raw["next_datetime_ms"]),
            wallet_id=int(raw["wallet_id"]),
            category_name=raw.get("category_name"),
            category_type=raw.get("category_type"),
            transfer_wallet_id=raw.get("transfer_wallet_id"),
            frequency=str(raw.get("frequency") or "monthly"),
            description=str(raw.get("description") or ""),
            active=bool(raw.get("active", True)),
        )


@dataclass
class OinkoinLedger:
    """Modelo em memória do arquivo de backup do Oinkoin."""

    raw: dict[str, Any] = field(default_factory=dict)
    source_path: str = ""
    schedules: list[ScheduledItem] = field(default_factory=list)
    fixed_record_ids: set[int] = field(default_factory=set)

    @classmethod
    def empty(cls) -> "OinkoinLedger":
        now_ms = int(time.time() * 1000)
        return cls(
            raw={
                "records": [],
                "categories": [
                    {
                        "name": tr("Food"),
                        "category_type": 0,
                        "last_used": now_ms,
                        "record_count": 0,
                        "color": "255:239:83:80",
                        "is_archived": 0,
                        "icon_emoji": None,
                        "sort_order": 0,
                        "icon": 61461,
                    },
                    {
                        "name": tr("Salary"),
                        "category_type": 1,
                        "last_used": now_ms,
                        "record_count": 0,
                        "color": "255:102:187:106",
                        "is_archived": 0,
                        "icon_emoji": None,
                        "sort_order": 1,
                        "icon": 61461,
                    },
                ],
                "recurrent_record_patterns": [],
                "record_tag_associations": [],
                "wallets": [
                    {
                        "id": 1,
                        "name": tr("Main wallet"),
                        "color": "255:61:174:233",
                        "icon": 62805,
                        "icon_emoji": None,
                        "initial_amount": 0.0,
                        "is_archived": 0,
                        "is_hidden": 0,
                        "is_default": 1,
                        "is_predefined": 0,
                        "sort_order": 0,
                        "currency": currency_code(),
                        "profile_id": 1,
                    }
                ],
                "profiles": [{"id": 1, "name": "Default", "is_default": 1, "sort_order": 0}],
                "budgets": [],
                "created_at": now_ms,
                "package_name": "com.github.emavgl.piggybankpro",
                "version": "1.16.4",
                "database_version": "34",
                "user_currencies": json.dumps(
                    {"mainCurrency": currency_code(), "currencies": [{"isoCode": currency_code(), "ratioToMain": 1.0}]}
                ),
                "preferences": {},
            }
        )

    @classmethod
    def from_file(cls, path: Path) -> "OinkoinLedger":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        for key in (
            "records",
            "categories",
            "recurrent_record_patterns",
            "record_tag_associations",
            "wallets",
            "profiles",
            "budgets",
        ):
            data.setdefault(key, [])

        # Importa padrões recorrentes nativos do Oinkoin, se existirem
        schedules: list[ScheduledItem] = []
        for idx, pat in enumerate(data.get("recurrent_record_patterns", []), start=1):
            try:
                schedules.append(
                    ScheduledItem(
                        id=int(pat.get("id", idx)),
                        title=str(pat.get("title") or pat.get("category_name") or tr("Recurring")),
                        value=float(pat.get("value", 0.0)),
                        next_datetime_ms=int(pat.get("datetime", int(time.time() * 1000))),
                        wallet_id=int(pat.get("wallet_id", 1)),
                        category_name=pat.get("category_name"),
                        category_type=pat.get("category_type"),
                        transfer_wallet_id=pat.get("transfer_wallet_id"),
                        frequency=str(pat.get("recurrent_period") or "monthly").lower(),
                        description=str(pat.get("description") or ""),
                        active=True,
                    )
                )
            except (TypeError, ValueError):
                continue

        return cls(raw=data, source_path=str(path), schedules=schedules)

    @classmethod
    def from_any_file(cls, path: Path) -> "OinkoinLedger":
        """Carrega formato nativo Koin (*.kbackup.json) ou importa Oinkoin (*_obackup.json)."""
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and "koin_encrypted_backup" in data:
            raise ValueError(tr("This backup is encrypted. Enter the password to decrypt it."))
        return cls._from_parsed_dict(data, str(path))

    @classmethod
    def from_encrypted_file(cls, path: Path, password: str) -> "OinkoinLedger":
        """Carrega backup criptografado (.kbackup.enc) usando a senha informada."""
        from .security import decrypt_backup_payload

        with open(path, "r", encoding="utf-8") as f:
            envelope = json.load(f)
        data = decrypt_backup_payload(envelope, password)
        return cls._from_parsed_dict(data, str(path))

    @classmethod
    def _from_parsed_dict(cls, data: dict[str, Any], source_path: str) -> "OinkoinLedger":
        if "koin_format_version" in data:
            schedules = [ScheduledItem.from_dict(x) for x in data.get("schedules", [])]
            fixed_ids = {
                int(r["id"]) for r in data.get("records", []) if r.get("is_fixed")
            }
            return cls(
                raw=data,
                source_path=source_path,
                schedules=schedules,
                fixed_record_ids=fixed_ids,
            )
        # Importação Oinkoin: normaliza tags inline para leitura rápida
        raw = dict(data)
        raw.setdefault("records", [])
        raw.setdefault("wallets", [])
        raw.setdefault("categories", [])
        raw.setdefault("record_tag_associations", [])
        raw.setdefault("budgets", [])
        tmap: dict[int, list[str]] = {}
        for item in raw.get("record_tag_associations", []):
            rid = int(item["record_id"])
            tmap.setdefault(rid, []).append(str(item["tag_name"]))
        for r in raw.get("records", []):
            rid = int(r.get("id") or 0)
            if "tags" not in r:
                r["tags"] = tmap.get(rid, [])
            r.setdefault("is_fixed", False)
        return cls(raw=raw, source_path=source_path)

    def to_koin_dict(self) -> dict[str, Any]:
        """Serializa no formato próprio Koin sem deepcopy pesado."""
        out = dict(self.raw)
        out["koin_format_version"] = 1
        out["app"] = "Koin"
        out["updated_at"] = int(time.time() * 1000)
        out["schedules"] = [s.to_dict() for s in self.schedules]
        for r in self.raw.get("records", []):
            r.pop("is_fixed", None)
            r.pop("classification", None)
            if "tags" not in r:
                r["tags"] = []
        return out

    def save_koin_backup(self, path: Path, compact: bool = False) -> None:
        if compact:
            text = json.dumps(self.to_koin_dict(), ensure_ascii=False, separators=(",", ":"))
        else:
            text = json.dumps(self.to_koin_dict(), ensure_ascii=False, indent=2)
        atomic_write_text(path, text)

    def save_encrypted_koin_backup(self, path: Path, password: str) -> None:
        from .security import encrypt_backup_payload

        envelope = encrypt_backup_payload(self.to_koin_dict(), password)
        atomic_write_text(path, json.dumps(envelope, ensure_ascii=False, separators=(",", ":")))

    def to_oinkoin_dict(self) -> dict[str, Any]:
        """Serializa mantendo 100% de compatibilidade com o formato _obackup.json."""
        out = copy.deepcopy(self.raw)
        out.pop("koin_format_version", None)
        out.pop("app", None)
        out.pop("updated_at", None)
        out.pop("schedules", None)
        out.pop("koin_tags", None)
        out.pop("koin_vaults", None)
        tag_assocs: list[dict[str, Any]] = []
        for r in out.get("records", []):
            rid = int(r.get("id") or 0)
            for t in r.pop("tags", []) or []:
                tag_assocs.append({"record_id": rid, "tag_name": t})
            r.pop("is_fixed", None)
            r.pop("classification", None)
        for c in out.get("categories", []):
            c.pop("classification", None)
        if tag_assocs:
            out["record_tag_associations"] = tag_assocs
        out["created_at"] = int(time.time() * 1000)
        return out

    def save_oinkoin_backup(self, path: Path) -> None:
        atomic_write_text(path, json.dumps(self.to_oinkoin_dict(), ensure_ascii=False, indent=2))

    @property
    def records(self) -> list[dict[str, Any]]:
        return self.raw["records"]

    @property
    def wallets(self) -> list[dict[str, Any]]:
        return self.raw["wallets"]

    @property
    def categories(self) -> list[dict[str, Any]]:
        return self.raw["categories"]

    @property
    def tag_associations(self) -> list[dict[str, Any]]:
        return self.raw["record_tag_associations"]

    def main_currency(self) -> str:
        raw_uc = self.raw.get("user_currencies")
        if isinstance(raw_uc, str):
            try:
                parsed = json.loads(raw_uc)
                return str(parsed.get("mainCurrency") or "BRL")
            except json.JSONDecodeError:
                pass
        return "BRL"

    def wallet_map(self) -> dict[int, dict[str, Any]]:
        return {int(w["id"]): w for w in self.wallets if "id" in w}

    def wallet_balances(self) -> dict[int, float]:
        """Calcula o saldo atual de cada carteira a partir de initial_amount + records."""
        balances: dict[int, float] = {}
        for w in self.wallets:
            wid = int(w["id"])
            balances[wid] = float(w.get("initial_amount") or 0.0)

        for r in self.records:
            wid = r.get("wallet_id")
            val = float(r.get("value") or 0.0)
            if wid is not None and int(wid) in balances:
                balances[int(wid)] += val

            twid = r.get("transfer_wallet_id")
            if twid is not None and int(twid) in balances:
                tval = r.get("transfer_value")
                credit = abs(float(tval)) if tval is not None else abs(val)
                balances[int(twid)] += credit
        return balances

    def excluded_wallet_ids(self) -> set[int]:
        """Retorna IDs de carteiras marcadas para ficarem fora dos relatórios/saldo (ex: VT, Bilhete Único)."""
        return {int(w["id"]) for w in self.wallets if "id" in w and w.get("exclude_from_reports")}

    def total_balance(self, include_hidden: bool = False) -> float:
        balances = self.wallet_balances()
        total = 0.0
        for w in self.wallets:
            if w.get("is_archived") or w.get("exclude_from_reports"):
                continue
            if not include_hidden and w.get("is_hidden"):
                continue
            total += balances.get(int(w["id"]), 0.0)
        return total

    def next_record_id(self) -> int:
        if not self.records:
            return 1
        return max(int(r.get("id") or 0) for r in self.records) + 1

    def next_schedule_id(self) -> int:
        if not self.schedules:
            return 1
        return max(s.id for s in self.schedules) + 1

    def next_wallet_id(self) -> int:
        if not self.wallets:
            return 1
        return max(int(w.get("id") or 0) for w in self.wallets) + 1

    def add_wallet(
        self,
        name: str,
        initial_amount: float = 0.0,
        color_hex: str = "#3daee9",
        currency: str = "",
        is_hidden: bool = False,
        exclude_from_reports: bool = False,
    ) -> dict[str, Any]:
        """Cria uma nova carteira compatível com o formato Oinkoin."""
        clean_name = name.strip()
        if not clean_name:
            raise ValueError(tr("The wallet name is required."))
        wid = self.next_wallet_id()
        w = {
            "id": wid,
            "name": clean_name,
            "color": hex_to_argb_str(color_hex),
            "icon": 62805,
            "icon_emoji": None,
            "initial_amount": float(initial_amount),
            "is_archived": 0,
            "is_hidden": 1 if is_hidden else 0,
            "exclude_from_reports": 1 if exclude_from_reports else 0,
            "is_default": 0,
            "is_predefined": 0,
            "sort_order": len(self.wallets),
            "currency": (currency or currency_code()).strip().upper(),
            "profile_id": 1,
        }
        self.wallets.append(w)
        return w

    def update_wallet(
        self,
        wallet_id: int,
        name: str,
        initial_amount: float = 0.0,
        color_hex: str = "#3daee9",
        currency: str = "",
        is_hidden: bool = False,
        is_archived: bool = False,
        exclude_from_reports: bool = False,
    ) -> bool:
        """Atualiza dados de uma carteira existente."""
        clean_name = name.strip()
        if not clean_name:
            raise ValueError(tr("The wallet name is required."))
        target = next((w for w in self.wallets if int(w.get("id", -1)) == int(wallet_id)), None)
        if target is None:
            return False
        target["name"] = clean_name
        target["initial_amount"] = float(initial_amount)
        target["color"] = hex_to_argb_str(color_hex)
        target["currency"] = (currency or currency_code()).strip().upper()
        target["is_hidden"] = 1 if is_hidden else 0
        target["is_archived"] = 1 if is_archived else 0
        target["exclude_from_reports"] = 1 if exclude_from_reports else 0
        return True

    # ---------------- Cofres (Vaults) — isolados do resumo total ----------------

    @property
    def vaults(self) -> list[dict[str, Any]]:
        return self.raw.setdefault("koin_vaults", [])

    def next_vault_id(self) -> int:
        if not self.vaults:
            return 1
        return max(int(v.get("id") or 0) for v in self.vaults) + 1

    def total_vaults_balance(self) -> float:
        return round(sum(float(v.get("balance") or 0.0) for v in self.vaults), 2)

    def add_vault(
        self,
        name: str,
        initial_amount: float = 0.0,
        goal: float = 0.0,
        color_hex: str = "#8e44ad",
        notes: str = "",
    ) -> dict[str, Any]:
        clean = name.strip()
        if not clean:
            raise ValueError(tr("The vault name is required."))
        init_amt = max(0.0, float(initial_amount))
        goal_amt = max(0.0, float(goal))
        now_ms = int(time.time() * 1000)
        history: list[dict[str, Any]] = []
        if init_amt > 0:
            history.append({
                "id": 1,
                "kind": "deposit",
                "amount": round(init_amt, 2),
                "wallet_id": None,
                "datetime": now_ms,
                "note": tr("Initial vault balance"),
            })
        vault = {
            "id": self.next_vault_id(),
            "name": clean,
            "balance": round(init_amt, 2),
            "goal": round(goal_amt, 2),
            "color": (color_hex or "#8e44ad").strip(),
            "notes": notes.strip(),
            "created_at": now_ms,
            "history": history,
        }
        self.vaults.append(vault)
        return vault

    def update_vault(
        self,
        vault_id: int,
        name: str,
        goal: float = 0.0,
        color_hex: str = "#8e44ad",
        notes: str = "",
    ) -> bool:
        clean = name.strip()
        if not clean:
            raise ValueError(tr("The vault name is required."))
        target = next((v for v in self.vaults if int(v.get("id", -1)) == int(vault_id)), None)
        if target is None:
            return False
        target["name"] = clean
        target["goal"] = round(max(0.0, float(goal)), 2)
        target["color"] = (color_hex or "#8e44ad").strip()
        target["notes"] = notes.strip()
        return True

    def delete_vault(self, vault_id: int) -> bool:
        vid = int(vault_id)
        before = len(self.vaults)
        self.raw["koin_vaults"] = [v for v in self.vaults if int(v.get("id", -1)) != vid]
        return len(self.vaults) < before

    def move_vault_funds(
        self,
        vault_id: int,
        kind: str,  # "deposit" | "withdraw"
        amount: float,
        wallet_id: int | None = None,
        note: str = "",
        datetime_ms: int | None = None,
    ) -> dict[str, Any]:
        amt = round(abs(float(amount)), 2)
        if amt <= 0:
            raise ValueError(tr("The amount must be greater than zero."))
        target = next((v for v in self.vaults if int(v.get("id", -1)) == int(vault_id)), None)
        if target is None:
            raise ValueError(tr("Vault not found."))

        ts = int(datetime_ms if datetime_ms is not None else time.time() * 1000)
        cur_bal = float(target.get("balance") or 0.0)
        if kind == "withdraw":
            if amt > cur_bal + 1e-6:
                raise ValueError(tr("The vault balance is too low for this withdrawal."))
            target["balance"] = round(cur_bal - amt, 2)
            if wallet_id is not None and int(wallet_id) >= 0:
                self.add_record(
                    kind="income",
                    amount=amt,
                    wallet_id=int(wallet_id),
                    title=tr("Withdrawal from vault: {name}", name=target["name"]),
                    category_name=tr("Vault"),
                    datetime_ms=ts,
                    description=note.strip(),
                )
        elif kind == "deposit":
            target["balance"] = round(cur_bal + amt, 2)
            if wallet_id is not None and int(wallet_id) >= 0:
                self.add_record(
                    kind="expense",
                    amount=amt,
                    wallet_id=int(wallet_id),
                    title=tr("Deposit to vault: {name}", name=target["name"]),
                    category_name=tr("Vault"),
                    datetime_ms=ts,
                    description=note.strip(),
                )
        else:
            raise ValueError(tr("Invalid vault operation."))

        hist = target.setdefault("history", [])
        next_hid = (max((int(h.get("id") or 0) for h in hist), default=0) + 1)
        hist.insert(0, {
            "id": next_hid,
            "kind": kind,
            "amount": round(amt, 2),
            "wallet_id": int(wallet_id) if (wallet_id is not None and int(wallet_id) >= 0) else None,
            "datetime": ts,
            "note": note.strip(),
        })
        return target

    def add_record(
        self,
        kind: str,  # "expense" | "income" | "transfer"
        amount: float,
        wallet_id: int,
        title: str,
        category_name: str | None = None,
        transfer_wallet_id: int | None = None,
        datetime_ms: int | None = None,
        description: str = "",
        tags: list[str] | None = None,
        timezone_name: str = "",
    ) -> dict[str, Any]:
        """Adiciona despesa, receita ou transferência no formato exato do Oinkoin."""
        amt = round(abs(float(amount)), 2)
        if amt <= 0:
            raise ValueError(tr("The amount must be greater than zero."))
        ts = int(datetime_ms if datetime_ms is not None else time.time() * 1000)
        rid = self.next_record_id()
        timezone_name = timezone_name or local_timezone_name()

        wmap = self.wallet_map()
        profile_id = int(wmap.get(wallet_id, {}).get("profile_id") or 1)

        if kind == "transfer":
            if transfer_wallet_id is None or transfer_wallet_id == wallet_id:
                raise ValueError(tr("A transfer needs a destination wallet different from the source."))
            rec = {
                "id": rid,
                "title": title or None,
                "value": -amt,
                "datetime": ts,
                "timezone": timezone_name,
                "category_name": None,
                "category_type": None,
                "description": description or None,
                "recurrence_id": None,
                "wallet_id": int(wallet_id),
                "transfer_wallet_id": int(transfer_wallet_id),
                "transfer_value": None,
                "profile_id": profile_id,
                "tags": [t.strip() for t in (tags or []) if t.strip()],
                "is_fixed": False,
            }
        elif kind == "income":
            rec = {
                "id": rid,
                "title": title,
                "value": amt,
                "datetime": ts,
                "timezone": timezone_name,
                "category_name": category_name or tr("Salary"),
                "category_type": 1,
                "description": description,
                "recurrence_id": None,
                "wallet_id": int(wallet_id),
                "transfer_wallet_id": None,
                "transfer_value": None,
                "profile_id": profile_id,
                "tags": [t.strip() for t in (tags or []) if t.strip()],
                "is_fixed": False,
            }
        else:  # expense
            rec = {
                "id": rid,
                "title": title,
                "value": -amt,
                "datetime": ts,
                "timezone": timezone_name,
                "category_name": category_name or tr("Other"),
                "category_type": 0,
                "description": description,
                "recurrence_id": None,
                "wallet_id": int(wallet_id),
                "transfer_wallet_id": None,
                "transfer_value": None,
                "profile_id": profile_id,
                "tags": [t.strip() for t in (tags or []) if t.strip()],
                "is_fixed": False,
            }

        self.records.append(rec)
        if tags:
            for tag in tags:
                clean = tag.strip()
                if clean:
                    self.tag_associations.append({"record_id": rid, "tag_name": clean})
        return rec

    def delete_record(self, record_id: int) -> bool:
        before = len(self.records)
        self.raw["records"] = [r for r in self.records if int(r.get("id", -1)) != record_id]
        self.raw["record_tag_associations"] = [
            t for t in self.tag_associations if int(t.get("record_id", -1)) != record_id
        ]
        return len(self.records) < before

    def tags_by_record(self) -> dict[int, list[str]]:
        out: dict[int, list[str]] = {}
        for r in self.records:
            if "tags" in r and r["tags"]:
                out[int(r["id"])] = [str(t) for t in r["tags"]]
        for item in self.tag_associations:
            rid = int(item["record_id"])
            lst = out.setdefault(rid, [])
            t = str(item["tag_name"])
            if t not in lst:
                lst.append(t)
        return out

    def all_tags(self) -> list[str]:
        found = {str(t).strip().lstrip("#") for t in self.raw.get("koin_tags", []) if str(t).strip()}
        for t in self.tag_associations:
            val = str(t.get("tag_name") or "").strip().lstrip("#")
            if val:
                found.add(val)
        for r in self.records:
            for t in r.get("tags", []) or []:
                val = str(t).strip().lstrip("#")
                if val:
                    found.add(val)
        return sorted(found)

    def add_tag(self, tag_name: str) -> str:
        clean = tag_name.strip().lstrip("#")
        if not clean:
            raise ValueError(tr("The tag name cannot be empty."))
        tags = self.raw.setdefault("koin_tags", [])
        if clean not in tags:
            tags.append(clean)
        return clean

    def delete_tag(self, tag_name: str) -> bool:
        clean = tag_name.strip().lstrip("#")
        if not clean:
            return False
        changed = False
        koin_tags = self.raw.get("koin_tags", [])
        if clean in koin_tags:
            self.raw["koin_tags"] = [t for t in koin_tags if t != clean]
            changed = True
        before_assoc = len(self.tag_associations)
        self.raw["record_tag_associations"] = [
            t for t in self.tag_associations if str(t.get("tag_name") or "").strip().lstrip("#") != clean
        ]
        if len(self.tag_associations) < before_assoc:
            changed = True
        for r in self.records:
            r_tags = r.get("tags")
            if isinstance(r_tags, list) and clean in r_tags:
                r["tags"] = [t for t in r_tags if t != clean]
                changed = True
        return changed

    @property
    def budgets(self) -> list[dict[str, Any]]:
        return self.raw.setdefault("budgets", [])

    def set_budget(self, category_name: str, monthly_limit: float) -> None:
        cat = category_name.strip()
        if not cat:
            raise ValueError(tr("Select a category."))
        lim = float(monthly_limit)
        if lim <= 0:
            raise ValueError(tr("The monthly limit must be greater than zero."))
        for b in self.budgets:
            if str(b.get("category_name") or "").lower() == cat.lower():
                b["category_name"] = cat
                b["limit"] = lim
                return
        self.budgets.append({"category_name": cat, "limit": lim})

    def delete_budget(self, category_name: str) -> bool:
        before = len(self.budgets)
        cat_low = category_name.strip().lower()
        self.raw["budgets"] = [
            b for b in self.budgets if str(b.get("category_name") or "").strip().lower() != cat_low
        ]
        return len(self.budgets) < before

    def category_classification_map(self) -> dict[tuple[str, int | None], str]:
        """Mapeia (nome_normalizado, category_type) -> 'fixed' | 'variable' | 'unset'."""
        out: dict[tuple[str, int | None], str] = {}
        for c in self.categories:
            cname = str(c.get("name") or "").strip().lower()
            ctype = c.get("category_type")
            cls = str(c.get("classification") or "unset")
            if cls not in ("fixed", "variable", "unset"):
                cls = "unset"
            out[(cname, ctype)] = cls
        return out

    def get_category_classification(self, category_name: str, category_type: int | None) -> str:
        cname = (category_name or "").strip().lower()
        if not cname:
            return "unset"
        cmap = self.category_classification_map()
        if (cname, category_type) in cmap:
            return cmap[(cname, category_type)]
        for (kname, _), cls in cmap.items():
            if kname == cname:
                return cls
        return "unset"

    def set_category_classification(
        self,
        category_name: str,
        category_type: int | None,
        classification: str,
    ) -> bool:
        cls = classification if classification in ("fixed", "variable", "unset") else "unset"
        target_low = (category_name or "").strip().lower()
        for c in self.categories:
            cname = str(c.get("name") or "").strip().lower()
            if cname == target_low and c.get("category_type") == category_type:
                c["classification"] = cls
                return True
        return False

    def add_category(
        self,
        name: str,
        category_type: int,
        color_hex: str = "#3daee9",
        classification: str = "unset",
    ) -> dict[str, Any]:
        clean = name.strip()
        if not clean:
            raise ValueError(tr("The category name is required."))
        ctype = 1 if int(category_type) == 1 else 0
        for c in self.categories:
            if str(c.get("name") or "").strip().lower() == clean.lower() and c.get("category_type") == ctype:
                raise ValueError(tr("A category with this name already exists for this type."))
        cls = classification if classification in ("fixed", "variable", "unset") else "unset"
        cat = {
            "name": clean,
            "category_type": ctype,
            "last_used": int(time.time() * 1000),
            "record_count": 0,
            "color": hex_to_argb_str(color_hex),
            "is_archived": 0,
            "icon_emoji": None,
            "sort_order": len(self.categories),
            "icon": 61461,
            "classification": cls,
        }
        self.categories.append(cat)
        return cat

    def get_record_classification(self, record: dict[str, Any]) -> str:
        """Retorna 'fixed', 'variable' ou 'unset' diretamente a partir da categoria do lançamento."""
        if record.get("transfer_wallet_id") is not None:
            return "unset"
        ctype = record.get("category_type")
        if ctype is None:
            val = float(record.get("value") or 0.0)
            ctype = 1 if val > 0 else 0
        return self.get_category_classification(str(record.get("category_name") or ""), ctype)

    def get_classification(self, record_id: int) -> str:
        """Retorna 'fixed', 'variable' ou 'unset' diretamente da categoria do lançamento."""
        rid = int(record_id)
        for r in self.records:
            if int(r.get("id", -1)) == rid:
                return self.get_record_classification(r)
        return "unset"

    def set_classification(self, record_id: int, classification: str) -> None:
        """Compatibilidade: atualiza a natureza na categoria do lançamento informado."""
        rid = int(record_id)
        for r in self.records:
            if int(r.get("id", -1)) == rid:
                if r.get("transfer_wallet_id") is not None:
                    return
                ctype = r.get("category_type")
                if ctype is None:
                    val = float(r.get("value") or 0.0)
                    ctype = 1 if val > 0 else 0
                cname = str(r.get("category_name") or "").strip()
                if cname:
                    if not self.set_category_classification(cname, ctype, classification):
                        self.add_category(cname, ctype, classification=classification)
                return

    def is_fixed(self, record_id: int) -> bool:
        return self.get_classification(record_id) == "fixed"

    def set_fixed(self, record_id: int, fixed: bool) -> None:
        self.set_classification(record_id, "fixed" if fixed else "unset")

    def update_record(
        self,
        record_id: int,
        kind: str,
        amount: float,
        wallet_id: int,
        title: str,
        category_name: str | None = None,
        transfer_wallet_id: int | None = None,
        datetime_ms: int | None = None,
        description: str = "",
        tags: list[str] | None = None,
    ) -> bool:
        """Atualiza um lançamento existente preservando seu ID."""
        rid = int(record_id)
        amt = round(abs(float(amount)), 2)
        if amt <= 0:
            raise ValueError(tr("The amount must be greater than zero."))
        target = next((r for r in self.records if int(r.get("id", -1)) == rid), None)
        if target is None:
            return False

        if kind == "transfer":
            if transfer_wallet_id is None or transfer_wallet_id == wallet_id:
                raise ValueError(tr("A transfer needs a destination wallet different from the source."))
            target["title"] = title or None
            target["value"] = -amt
            target["category_name"] = None
            target["category_type"] = None
            target["wallet_id"] = int(wallet_id)
            target["transfer_wallet_id"] = int(transfer_wallet_id)
            target["description"] = description or None
        elif kind == "income":
            target["title"] = title
            target["value"] = amt
            target["category_name"] = category_name or tr("Salary")
            target["category_type"] = 1
            target["wallet_id"] = int(wallet_id)
            target["transfer_wallet_id"] = None
            target["description"] = description
        else:
            target["title"] = title
            target["value"] = -amt
            target["category_name"] = category_name or tr("Other")
            target["category_type"] = 0
            target["wallet_id"] = int(wallet_id)
            target["transfer_wallet_id"] = None
            target["description"] = description

        if datetime_ms is not None:
            target["datetime"] = int(datetime_ms)

        self.raw["record_tag_associations"] = [
            t for t in self.tag_associations if int(t.get("record_id", -1)) != rid
        ]
        clean_tags = [t.strip() for t in (tags or []) if t.strip()]
        target["tags"] = clean_tags
        for clean in clean_tags:
            self.tag_associations.append({"record_id": rid, "tag_name": clean})
        return True


def _parse_money(raw: str) -> float:
    s = raw.strip().replace(" ", "").replace("\u00a0", "")
    for sym in ("R$", "US$", "$", "€", "£"):
        s = s.replace(sym, "")
    if not s:
        raise ValueError(tr("Empty amount"))
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg = True
        s = s[1:-1]
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    val = float(s)
    return -abs(val) if neg else val


def _parse_csv_datetime_ms(raw: str) -> int:
    s = raw.strip()
    if not s:
        return int(time.time() * 1000)
    parsed = parse_datetime(s)
    return int(parsed.timestamp() * 1000) if parsed else int(time.time() * 1000)


def parse_csv_transactions(csv_text: str) -> list[dict[str, Any]]:
    """Interpreta texto CSV colado pelo usuário em registros (expense, income ou transfer)."""
    import csv as _csv
    import io as _io

    lines = [ln for ln in csv_text.strip().splitlines() if ln.strip()]
    if not lines:
        return []

    sample = "\n".join(lines[:5])
    sep = ";" if sample.count(";") >= sample.count(",") else ","
    if "\t" in sample and sample.count("\t") > max(sample.count(";"), sample.count(",")):
        sep = "\t"

    rows = list(_csv.reader(_io.StringIO("\n".join(lines)), delimiter=sep))
    if not rows:
        return []

    header_tokens = {c.strip().lower() for c in rows[0]}
    known_headers = {
        "data", "date", "titulo", "título", "title", "descricao", "descrição", "description", "historico",
        "histórico", "kind",
        "valor", "value", "amount", "tipo", "type", "categoria", "category",
        "carteira", "wallet", "destino", "destination", "transfer_wallet", "tags", "etiquetas",
    }
    has_header = len(header_tokens & known_headers) >= 2
    col_map: dict[str, int] = {}
    data_rows = rows
    if has_header:
        for idx, col in enumerate(rows[0]):
            col_map[col.strip().lower()] = idx
        data_rows = rows[1:]

    def _pick(row: list[str], names: tuple[str, ...], fallback_idx: int | None = None) -> str:
        for nm in names:
            if nm in col_map and col_map[nm] < len(row):
                return row[col_map[nm]].strip()
        if fallback_idx is not None and fallback_idx < len(row):
            return row[fallback_idx].strip()
        return ""

    parsed: list[dict[str, Any]] = []
    for row in data_rows:
        if not any(c.strip() for c in row):
            continue
        if has_header:
            date_raw = _pick(row, ("data", "date"))
            title_raw = _pick(row, ("titulo", "título", "title", "descricao", "descrição", "description", "historico", "histórico"))
            val_raw = _pick(row, ("valor", "value", "amount"))
            kind_raw = _pick(row, ("tipo", "type", "kind")).lower()
            cat_raw = _pick(row, ("categoria", "category"))
            wallet_raw = _pick(row, ("carteira", "wallet"))
            dest_raw = _pick(row, ("destino", "destination", "transfer_wallet"))
            tags_raw = _pick(row, ("tags", "etiquetas"))
        else:
            # Sem cabeçalho: aceita [data, titulo, valor, (tipo?), (categoria?)] ou [titulo, valor]
            if len(row) == 2:
                date_raw, title_raw, val_raw = "", row[0].strip(), row[1].strip()
                kind_raw, cat_raw, wallet_raw, dest_raw, tags_raw = "", "", "", "", ""
            else:
                date_raw = row[0].strip()
                title_raw = row[1].strip() if len(row) > 1 else tr("CSV entry")
                val_raw = row[2].strip() if len(row) > 2 else "0"
                kind_raw = row[3].strip().lower() if len(row) > 3 else ""
                cat_raw = row[4].strip() if len(row) > 4 else ""
                wallet_raw = row[5].strip() if len(row) > 5 else ""
                dest_raw = row[6].strip() if len(row) > 6 else ""
                tags_raw = ""

        try:
            num = _parse_money(val_raw)
        except ValueError:
            continue
        if num == 0:
            continue

        if any(k in kind_raw for k in ("transf", "transfer")):
            kind = "transfer"
        elif any(k in kind_raw for k in ("entr", "receit", "incom", "cred", "+")):
            kind = "income"
        elif any(k in kind_raw for k in ("said", "desp", "expen", "deb", "-")):
            kind = "expense"
        else:
            kind = "income" if num > 0 else "expense"

        parsed.append(
            {
                "kind": kind,
                "amount": abs(num),
                "title": title_raw or (tr("CSV transfer") if kind == "transfer" else tr("CSV entry")),
                "category_name": cat_raw or None,
                "datetime_ms": _parse_csv_datetime_ms(date_raw),
                "wallet_name": wallet_raw,
                "transfer_wallet_name": dest_raw,
                "tags": [t.strip() for t in tags_raw.split(",") if t.strip()] if tags_raw else [],
            }
        )
    return parsed
