"""Разбор стратегий nfqws2 из вывода blockcheck2/blockcheckw и правка config zapret2."""

import json
import re

_ARG_START = re.compile(r"--(?:payload|lua-desync|out-range|in-range|filter-l7|filter-tcp|filter-udp)=")

# Служебные поля, которые не являются признаком провала стратегии.
_FAIL_STATUS = re.compile(r"fail|error|timeout|reject", re.I)


def extract_args(text):
    """Достаёт аргументы стратегии nfqws2 из строки вывода/отчёта (без --filter-*, --qnum)."""
    m = _ARG_START.search(text)
    if not m:
        return None
    keep = []
    for t in text[m.start():].split():
        if not t.startswith("--"):
            break
        quoted = any(c in t for c in '"}]')
        if quoted:
            for c in '"}]':
                if c in t:
                    t = t.split(c, 1)[0]
            if t.endswith(","):
                t = t[:-1]
        if t.startswith(("--filter-", "--qnum", "--new", "--lua-init")):
            continue
        if t:
            keep.append(t)
    return " ".join(keep) or None


def strategy_kind(args):
    a = (args or "").lower()
    if "quic" in a:
        return "quic"
    if "http_req" in a and "tls" not in a:
        return None            # порт 80 нас не интересует
    return "tls"


def clean_args(text):
    """Аргументы стратегии из вывода blockcheck2: без префикса nfqws2, --lua-init, фильтров и очередей."""
    t = re.sub(r"^nfqws2?\s+", "", (text or "").strip())
    t = extract_args(t) or t
    return " ".join(
        x for x in t.split()
        if not x.startswith(("--lua-init", "--hostlist-domains", "--filter-", "--qnum", "--new"))
    ).strip()


def _is_false(v):
    if v is False:
        return True
    if isinstance(v, int) and not isinstance(v, bool):
        return v == 0
    return isinstance(v, str) and v.strip().lower() in ("false", "fail", "failed", "error", "0")


def _collect_strategies(obj, out):
    if isinstance(obj, dict):
        # Служебные события ndjson-потока blockcheckw — не результаты.
        if obj.get("event") in ("progress", "neighbours"):
            return
        # Запись стратегии или узла с явным признаком провала: пропускаем только её,
        # не обрывая обход остальных записей (в т.ч. соседних элементов списка).
        w = obj.get("working")
        if isinstance(w, bool) and not w:
            return
        if "ok" in obj and _is_false(obj["ok"]):
            return
        if any(_is_false(obj.get(k)) for k in ("success", "passed", "verified", "pass") if k in obj):
            return
        # Исход отчёта (censored/nothing_works/not_blocked/broken) не отбрасывает
        # подтверждённые строки: при обрыве по сроку в отчёте уже могут быть рабочие
        # стратегии, а отчёт check перечисляет все проверенные с working:false.
        # Нерабочие записи отсекаются точечно выше (working:false, ok:false и т.п.).
        args = obj.get("strategy_args")
        if isinstance(args, list) and args and all(isinstance(x, str) for x in args):
            stats = obj.get("stats")
            if not (isinstance(stats, dict) and stats.get("successes") == 0):
                a = extract_args(" ".join(args))
                if a and a not in out:
                    out.append(a)
            return
        for k, v in obj.items():
            if str(k).lower() in ("status", "result", "verdict") and isinstance(v, str) and _FAIL_STATUS.search(v):
                return
            _collect_strategies(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _collect_strategies(v, out)
    elif isinstance(obj, str):
        st = obj.strip()
        if st.startswith(("{", "[")):
            try:
                _collect_strategies(json.loads(st), out)
                return
            except ValueError:
                pass
        a = extract_args(obj)
        if a and a not in out:
            out.append(a)


def json_strategies(obj, out=None):
    """Собирает рабочие стратегии из JSON-отчётов blockcheckw (старый и новый формат)."""
    if out is None:
        out = []
    _collect_strategies(obj, out)
    return out


_FAIL_LINE = re.compile(
    r'"working"\s*:\s*false|\b(?:fail|failed|not working|broken)\b|✗',
    re.I,
)
# Строка с итогом отчёта (outcome: censored и т.п.) — не стратегия, даже если в ней
# упомянуты аргументы. Слова censored/nothing_works/not_blocked сами по себе не
# отбрасывают валидные строки стратегий.
_OUTCOME_LINE = re.compile(r'^\s*(?:"?(?:outcome|result|verdict)"?\s*[:=])', re.I)


def text_strategies(text):
    """Аварийный разбор строк отчёта/ndjson, если JSON целиком не разобрался.

    Целый JSON-отчёт и отдельные JSON-строки разбираются как JSON (тогда слова
    censored/nothing_works/not_blocked в шапке не мешают). В простом тексте строки с
    явным провалом/итогом пропускаются, чтобы не добавить заведомо неработающую стратегию.
    """
    raw = str(text or "")
    stripped = raw.strip()
    if stripped.startswith(("{", "[")):
        try:
            return json_strategies(json.loads(stripped))
        except ValueError:
            pass
    out = []
    for ln in raw.splitlines():
        s = ln.strip()
        if s.startswith("{"):
            try:
                obj = json.loads(s)
            except ValueError:
                pass
            else:
                _collect_strategies(obj, out)
                continue
        if _FAIL_LINE.search(ln) or _OUTCOME_LINE.search(ln):
            continue
        a = extract_args(ln)
        if a:
            a = clean_args(a)
            if a and a not in out:
                out.append(a)
    return out


_BC2_FOUND = re.compile(
    r"(?:(\w+):\s*)?working strategy found for ipv(\d)\s+(\S+)\s*:\s*(.+?)\s*!{2,}\s*$")
_BC2_SUM = re.compile(r"^(\w+)\s+ipv(\d)\s+(\S+)\s*:\s*(nfqws2?\s.+)$")


def env_is_zero(env, name):
    """Выключена ли переменная в строке bc_env (`NAME=0`, `NAME="0"`, `NAME='0'`)."""
    return re.search(rf"(?:^|\s){re.escape(name)}\s*=\s*(?:\"0\"|'0'|0)(?=\s|$)", env or "") is not None


def parse_blockcheck2_line(line):
    """Разбирает строку blockcheck2 (сообщение о находке или итоговую строку report_print).

    Возвращает (test, domain, kind, args) либо None. Служебные строки pktws_curl_test с префиксом
    «- » и итоговые записи вида «not working» / «working without bypass» результатом не считаются;
    обычный HTTP (порт 80) пропускается, HTTP/3 (QUIC) сохраняется.
    """
    ln = str(line or "").rstrip("\r\n")
    if re.match(r"\s*-\s", ln):
        return None                       # «- testf ipv4 dom : ...» — строка попытки, не результат
    if re.search(r"\b(?:not working|working without bypass|test aborted)\b", ln, re.I):
        return None
    m = _BC2_FOUND.search(ln)
    if m:
        test, dom, args = m[1] or "", m[3], m[4]
    else:
        m = _BC2_SUM.match(ln)
        if not m:
            return None
        test, dom, args = m[1], m[3], m[4]
    if "http" in test and "https" not in test and "http3" not in test:
        return None
    args = re.sub(r"^nfqws2?\s+", "", args).strip()
    # В итоговых строках blockcheck2 бывает «: nfqws2 not working» / «... working without bypass» —
    # это не стратегия, а признак провала/обхода не требуется.
    if not args.startswith("--"):
        return None
    kind = "quic" if ("http3" in test or "quic" in test or "quic_initial" in args) else "tls"
    return test, dom, kind, args


def _dq_escape(value):
    """Экранирует значение для bash-строки в двойных кавычках, не ломая литеральные `\\1` и т.п."""
    s = str(value)
    out = []
    for i, c in enumerate(s):
        if c == "\\":
            nxt = s[i + 1] if i + 1 < len(s) else ""
            out.append("\\\\" if nxt == "" or nxt in '$`"\\\n' else "\\")
        elif c in '$`"':
            out.append("\\" + c)
        else:
            out.append(c)
    return "".join(out)


def set_var(text, name, value, quote=True):
    if quote:
        inner = _dq_escape(value)
        new = f'{name}="{inner}"'
    else:
        new = f"{name}={value}"
    pat = re.compile(
        rf'^{re.escape(name)}=(?:"(?:\\.|[^"\\])*"|\'[^\']*\'|[^\s#]*)',
        re.M,
    )
    if pat.search(text):
        return pat.sub(lambda m: new, text, count=1)
    return text.rstrip("\n") + "\n" + new + "\n"
