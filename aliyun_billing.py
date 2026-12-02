"""Pure-stdlib Alibaba Cloud BSSOpenApi read-only billing client."""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import json
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

SECRETS_FILE = Path(__file__).parent / "secrets.json"
BSS_ENDPOINT = "https://business.aliyuncs.com/"
BSS_VERSION = "2017-12-14"


def _percent_encode(s: str) -> str:
    return urllib.parse.quote(str(s), safe="-_.~")


def _sign_rpc(params: dict[str, str], secret: str) -> str:
    sorted_items = sorted(params.items(), key=lambda x: x[0])
    canonical = "&".join(f"{_percent_encode(k)}={_percent_encode(v)}" for k, v in sorted_items)
    string_to_sign = f"GET&%2F&{_percent_encode(canonical)}"
    mac = hmac.new(
        (secret + "&").encode("utf-8"),
        string_to_sign.encode("utf-8"),
        hashlib.sha1,
    )
    return base64.b64encode(mac.digest()).decode("utf-8")


def _call_bss(action: str, ak_id: str, ak_secret: str, extra: dict[str, str] | None = None) -> dict[str, Any]:
    now_utc = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    params: dict[str, str] = {
        "Format": "JSON",
        "Version": BSS_VERSION,
        "AccessKeyId": ak_id,
        "SignatureMethod": "HMAC-SHA1",
        "Timestamp": now_utc,
        "SignatureVersion": "1.0",
        "SignatureNonce": uuid.uuid4().hex,
        "Action": action,
    }
    if extra:
        params.update(extra)
    params["Signature"] = _sign_rpc(params, ak_secret)
    qs = urllib.parse.urlencode(params)
    req = urllib.request.Request(f"{BSS_ENDPOINT}?{qs}", method="GET")
    with urllib.request.urlopen(req, timeout=8) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _parse_money(val: Any) -> float:
    if val is None:
        return 0.0
    try:
        return float(str(val).replace(",", "").strip())
    except Exception:
        return 0.0


def fetch_aliyun_billing(month_str: str) -> dict[str, Any]:
    """Fetch account balance & monthly bill overview via read-only RAM AccessKey."""
    if not SECRETS_FILE.exists():
        return {"enabled": False}
    try:
        secrets = json.loads(SECRETS_FILE.read_text(encoding="utf-8"))
        ak_id = (secrets.get("aliyun_access_key_id") or "").strip()
        ak_secret = (secrets.get("aliyun_access_key_secret") or "").strip()
        if not ak_id or not ak_secret:
            return {"enabled": False}
    except Exception as e:
        return {"enabled": False, "error": str(e)}

    result: dict[str, Any] = {
        "enabled": True,
        "ok": False,
        "balance_cny": None,
        "month_gross_cny": None,
        "month_discount_cny": None,
        "month_payable_cny": None,
        "error": "",
    }

    try:
        bal = _call_bss("QueryAccountBalance", ak_id, ak_secret)
        if bal.get("Success"):
            data = bal.get("Data") or {}
            result["balance_cny"] = round(_parse_money(data.get("AvailableAmount")), 2)
        else:
            result["error"] = bal.get("Message") or bal.get("Code") or "QueryAccountBalance failed"
            return result
    except Exception as e:
        result["error"] = f"余额查询失败: {e}"
        return result

    try:
        bill = _call_bss("QueryBillOverview", ak_id, ak_secret, {"BillingCycle": month_str})
        if bill.get("Success"):
            items = ((bill.get("Data") or {}).get("Items") or {}).get("Item") or []
            gross = 0.0
            discount = 0.0
            payable = 0.0
            for it in items:
                pname = f"{it.get('ProductName', '')} {it.get('ProductCode', '')}".lower()
                if any(k in pname for k in ("bailian", "dashscope", "百炼", "灵积", "通义", "sfm")):
                    gross += _parse_money(it.get("PretaxGrossAmount"))
                    discount += _parse_money(it.get("InvoiceDiscount"))
                    payable += _parse_money(it.get("PretaxAmount"))
            result["month_gross_cny"] = round(gross, 2)
            result["month_discount_cny"] = round(discount, 2)
            result["month_payable_cny"] = round(payable, 2)
            result["ok"] = True
        else:
            result["error"] = bill.get("Message") or bill.get("Code") or "QueryBillOverview failed"
    except Exception as e:
        result["error"] = f"账单查询失败: {e}"

    return result


if __name__ == "__main__":
    m = dt.datetime.now().strftime("%Y-%m")
    print(json.dumps(fetch_aliyun_billing(m), ensure_ascii=False, indent=2))
