#!/usr/bin/env python3
"""Synthetic decision model of the postfiatd TxQ transaction queue.

Stdlib only. This model does NOT execute postfiatd and does not include
upstream code. It re-implements, in miniature, the fee-escalation
arithmetic, queue limits, ordering, admission, replacement, expiry and
retry rules read from the pinned upstream text (see REPORT.md for
path:line anchors), and checks each rule against a fixed expected value.
Ledger contents, transactor outcomes and account state are inputs.
"""
import hashlib
import json
import sys

BASE_LEVEL = 256
U64MAX = 2**64 - 1
MIN_MULTIPLIER = BASE_LEVEL * 500  # 128000


def mul_div(a, b, c):
    """Floor(a*b/c), capped at u64 max on overflow (mulDiv value_or)."""
    if c == 0:
        return U64MAX
    return min(a * b // c, U64MAX)


def fee_level_paid(effective_paid, base_fee):
    if effective_paid <= 0 or base_fee <= 0:
        return 0
    return mul_div(effective_paid, BASE_LEVEL, base_fee)


def scale_fee_level(current, target, multiplier):
    if current > target:
        return mul_div(multiplier, current * current, target * target)
    return BASE_LEVEL


def sum_first_squares(x):
    if x >= (1 << 21):
        return (False, U64MAX)
    return (True, x * (x + 1) * (2 * x + 1) // 6)


def escalated_series(current, series_size, target, multiplier):
    last = current + series_size - 1
    ok_last, sum_last = sum_first_squares(last)
    _, sum_cur = sum_first_squares(current - 1)
    if not ok_last:
        return (False, sum_last)
    total = multiplier * (sum_last - sum_cur)
    if total // (target * target) > U64MAX:
        return (False, U64MAX)
    return (True, total // (target * target))


def escalation_multiplier(fee_levels, minimum=MIN_MULTIPLIER):
    if not fee_levels:
        return minimum
    s = sorted(fee_levels)
    n = len(s)
    median = (s[n // 2] + s[(n - 1) // 2] + 1) // 2
    return max(median, minimum)


def txns_expected_update(expected, size, target, minimum, maximum,
                         time_leap, recent=()):
    """recent: prior pushed counts (circular buffer, capacity ignored)."""
    if time_leap:
        cut = 50  # 100 - slowConsensusDecreasePercent(50)
        upper = max(expected * cut // 100, minimum)
        return max(minimum, min(size * cut // 100, upper)), []
    if size > expected or size > target:
        buf = list(recent) + [size * 120 // 100]  # +20% normal increase
        top = max(buf)
        nxt = top if top >= expected else (expected * 9 + top) // 10
        if maximum is not None:
            nxt = min(nxt, maximum)
        return nxt, buf
    return expected, list(recent)


def max_queue_size(txns_expected, ledgers_in_queue=20, queue_min=2000):
    return max(txns_expected * ledgers_in_queue, queue_min)


def is_full(size, max_size, pct=100):
    return max_size is not None and size >= max_size * pct // 100


def increase(level, pct):
    return mul_div(level, 100 + pct, 100)


def replacement_ok(paid, queued_level, pct=25):
    return paid > increase(queued_level, pct)


def order_key(fee_level, tx_id, parent_hash):
    """Sort ascending by this key = fee desc, then (txID xor parent) asc."""
    return (-fee_level, tx_id ^ parent_hash)


def can_be_held(prev_txn_id=False, account_txn_id=False, fail_hard=False,
                last_valid=None, ledger_seq=100, buffer=2,
                account_in_queue=False, replacement=False, acct_count=0,
                max_per_account=10, is_ticket=False, fills_first_gap=False,
                next_is_seq=False):
    if prev_txn_id or account_txn_id or fail_hard:
        return "telCAN_NOT_QUEUE"
    if last_valid is not None and last_valid < ledger_seq + buffer:
        return "telCAN_NOT_QUEUE"
    if not account_in_queue or replacement:
        return "tesSUCCESS"
    if acct_count < max_per_account:
        return "tesSUCCESS"
    if is_ticket:
        return "telCAN_NOT_QUEUE_FULL"
    if not fills_first_gap:
        return "telCAN_NOT_QUEUE_FULL"
    if next_is_seq:
        return "tesSUCCESS"
    return "telCAN_NOT_QUEUE_FULL"


def blocker_admission(is_blocker, acct_count, replaces_lone):
    if not is_blocker:
        return "tesSUCCESS"
    if acct_count > 1:
        return "telCAN_NOT_QUEUE_BLOCKS"
    if acct_count == 1 and not replaces_lone:
        return "telCAN_NOT_QUEUE_BLOCKS"
    return "tesSUCCESS"


def queued_blocker_admission(acct_count, queued_is_blocker, same_seq):
    if acct_count == 1 and queued_is_blocker and not same_seq:
        return "telCAN_NOT_QUEUE_BLOCKED"
    return "tesSUCCESS"


def balance_admission(total_fee, balance, reserve, base):
    if total_fee >= balance or (reserve > 10 * base and total_fee >= reserve):
        return "telCAN_NOT_QUEUE_BALANCE"
    return "tesSUCCESS"


def full_queue_decision(paid, end_fee, end_count, end_levels):
    """Return (effective_level, evict_last_of_end_account)."""
    if end_fee > paid or end_count == 1:
        effective = end_fee
    else:
        effective = sum(end_levels) // end_count
    return effective, paid > effective


def accept_step(paid, required, outcome, retries, retry_penalty=False):
    """One accept() candidate. outcome: applied|tef|tem|ter.
    Returns (action, retries_after, penalty) where action is
    apply|drop|keep|stop (stop = fee below required, break loop)."""
    if paid < required:
        return ("stop", retries, None)
    if outcome == "applied":
        return ("apply", retries, None)
    if outcome in ("tef", "tem") or retries <= 0:
        penalty = "retryPenalty" if retries <= 0 else "dropPenalty"
        return ("drop", retries, penalty)
    if retry_penalty and retries > 2:
        retries = 1
    else:
        retries -= 1
    return ("keep", retries, None)


def near_full_drop(drop_penalty, acct_size, queue_size, max_size, is_ticket):
    if drop_penalty and acct_size > 1 and is_full(queue_size, max_size, 95):
        return "drop-self" if is_ticket else "drop-last-of-account"
    return "keep"


def expiry(last_valid, ledger_seq):
    if last_valid is not None and last_valid <= ledger_seq:
        return ("erase", "dropPenalty")
    return ("keep", None)


def min_processing_fee_level(full, lowest_queued_level):
    return lowest_queued_level + 1 if full else BASE_LEVEL


def fee_metrics_setup(minimum, target, maximum, standalone=False,
                      minimum_sa=1000):
    min_count = minimum_sa if standalone else minimum
    target_count = min_count if target < min_count else target
    if maximum is None:
        max_count = None
    else:
        max_count = target_count if maximum < target_count else maximum
    return (min_count, target_count, max_count, min_count)


def clamp_config(normal_pct, slow_pct):
    return (max(0, min(normal_pct, 1000)), max(0, min(slow_pct, 100)))


CASES = []


def case(cid, stage, desc, expected, observed):
    CASES.append({"id": cid, "stage": stage, "description": desc,
                  "expected": repr(expected), "observed": repr(observed),
                  "pass": expected == observed})


def build():
    # Fee level paid: mulDiv(effective, 256, baseFee)
    case("FL01", "fee-level", "fee equals base fee", 256, fee_level_paid(10, 10))
    case("FL02", "fee-level", "fee double base fee", 512, fee_level_paid(20, 10))
    case("FL04", "fee-level", "zero effective fee paid", 0, fee_level_paid(0, 10))
    case("FL06", "fee-level", "huge fee saturates at u64 max", U64MAX,
         fee_level_paid(U64MAX, 1))

    # scaleFeeLevel: baseLevel at/below target, quadratic above
    case("FE02", "escalation", "current equals target, no escalation", 256,
         scale_fee_level(256, 256, MIN_MULTIPLIER))
    case("FE03", "escalation", "one over target 256", 129001,
         scale_fee_level(257, 256, MIN_MULTIPLIER))
    case("FE04", "escalation", "double target quadruples multiplier", 512000,
         scale_fee_level(512, 256, MIN_MULTIPLIER))
    case("FE05", "escalation", "triple target, nine times multiplier", 1152000,
         scale_fee_level(768, 256, MIN_MULTIPLIER))
    case("FE06", "escalation", "minimum target 32, one over", 136125,
         scale_fee_level(33, 32, MIN_MULTIPLIER))

    # escalatedSeriesFeeLevel / sumOfFirstSquares
    case("ES03", "series", "sum of first squares at 0x1FFFFF",
         (True, 0x2AAAA8AAAAB00000), sum_first_squares(0x1FFFFF))
    case("ES04", "series", "sum of first squares overflow at 0x200000",
         (False, U64MAX), sum_first_squares(0x200000))
    case("ES05", "series", "series of one over target", (True, 1210),
         escalated_series(11, 1, 10, 1000))
    case("ES06", "series", "series of two accumulates escalating levels",
         (True, 2650), escalated_series(11, 2, 10, 1000))
    case("ES07", "series", "series of three", (True, 4340),
         escalated_series(11, 3, 10, 1000))
    case("ES08", "series", "series reaching overflow bound rejected",
         (False, U64MAX), escalated_series(1 << 21, 1, 10, 1000))

    # FeeMetrics::update multiplier (median, floored at minimum)
    case("FM01", "metrics", "empty ledger resets to minimum multiplier",
         128000, escalation_multiplier([]))
    case("FM02", "metrics", "single base-level fee floored at minimum",
         128000, escalation_multiplier([256]))
    case("FM03", "metrics", "even count averages middle pair", 250000,
         escalation_multiplier([200000, 300000]))
    case("FM05", "metrics", "odd count takes middle element", 200000,
         escalation_multiplier([900000, 100000, 200000]))

    # FeeMetrics::update txnsExpected
    case("FM06", "metrics", "slow consensus halves large expectation",
         (7500, []), txns_expected_update(15000, 15000, 256, 32, None, True))
    case("FM07", "metrics", "slow consensus clamps at minimum", (32, []),
         txns_expected_update(100, 6, 256, 32, None, True))
    case("FM09", "metrics", "normal growth: size+20% adopted", (360, [360]),
         txns_expected_update(256, 300, 256, 32, None, False))
    case("FM10", "metrics", "normal shrink moves 10% toward recent max",
         (486, [360]), txns_expected_update(500, 300, 256, 32, None, False))
    case("FM12", "metrics", "growth capped by maximumTxnInLedger",
         (300, [360]), txns_expected_update(256, 300, 256, 32, 300, False))

    # Queue size limits
    case("QL01", "limits", "max size floor is queueSizeMin 2000", 2000,
         max_queue_size(32))
    case("QL02", "limits", "max size is 20 ledgers of expected", 5120,
         max_queue_size(256))
    case("QL03", "limits", "isFull at exactly max size", True,
         is_full(2000, 2000))
    case("QL05", "limits", "isFull 95 percent threshold", True,
         is_full(1900, 2000, 95))
    case("QL07", "limits", "min processing level when full", 513,
         min_processing_fee_level(True, 512))

    # Ordering: fee descending, (txID xor parentHash) ascending on ties
    cands = [(512, 0x10), (1024, 0xFF), (512, 0x02), (256, 0x00)]
    ordered = sorted(cands, key=lambda c: order_key(c[0], c[1], 0x00))
    case("OR01", "ordering", "highest fee first, tie by txID ascending",
         [(1024, 0xFF), (512, 0x02), (512, 0x10), (256, 0x00)], ordered)
    ordered2 = sorted(cands, key=lambda c: order_key(c[0], c[1], 0xFF))
    case("OR02", "ordering", "parent hash xor reorders equal-fee ties",
         [(1024, 0xFF), (512, 0x10), (512, 0x02), (256, 0x00)], ordered2)

    # Replacement: strictly more than queued level + 25%
    case("RP01", "replacement", "exactly +25% is not enough", False,
         replacement_ok(640, 512))
    case("RP02", "replacement", "one level above +25% replaces", True,
         replacement_ok(641, 512))

    # canBeHeld admission
    case("AD01", "admission", "PreviousTxnID never held", "telCAN_NOT_QUEUE",
         can_be_held(prev_txn_id=True))
    case("AD03", "admission", "LastLedgerSequence inside buffer",
         "telCAN_NOT_QUEUE", can_be_held(last_valid=101, ledger_seq=100))
    case("AD04", "admission", "LastLedgerSequence at buffer edge held",
         "tesSUCCESS", can_be_held(last_valid=102, ledger_seq=100))
    case("AD05", "admission", "account at per-account limit 10",
         "telCAN_NOT_QUEUE_FULL",
         can_be_held(account_in_queue=True, acct_count=10))
    case("AD07", "admission", "ticket cannot fill sequence gap at limit",
         "telCAN_NOT_QUEUE_FULL",
         can_be_held(account_in_queue=True, acct_count=10, is_ticket=True,
                     fills_first_gap=True, next_is_seq=True))
    case("AD08", "admission", "gap-filling sequence allowed past limit",
         "tesSUCCESS",
         can_be_held(account_in_queue=True, acct_count=10,
                     fills_first_gap=True, next_is_seq=True))

    # Blockers and balance guard
    case("BL01", "blocker", "blocker alone in empty account queue",
         "tesSUCCESS", blocker_admission(True, 0, False))
    case("BL02", "blocker", "blocker with other queued txs",
         "telCAN_NOT_QUEUE_BLOCKS", blocker_admission(True, 2, False))
    case("BL04", "blocker", "non-blocker behind queued blocker",
         "telCAN_NOT_QUEUE_BLOCKED", queued_blocker_admission(1, True, False))
    case("BL05", "balance", "fees in flight reach balance",
         "telCAN_NOT_QUEUE_BALANCE", balance_admission(100, 100, 20, 1))
    case("BL06", "balance", "fees in flight reach reserve",
         "telCAN_NOT_QUEUE_BALANCE", balance_admission(20, 1000, 20, 1))

    # Full-queue eviction by effective (average) fee level
    case("FQ01", "full-queue", "higher fee evicts cheapest account tail",
         (300, True), full_queue_decision(400, 100, 2, [500, 100]))
    case("FQ02", "full-queue", "lower fee rejected, average protects tail",
         (300, False), full_queue_decision(250, 100, 2, [500, 100]))
    case("FQ03", "full-queue", "single-tx tail uses its own level",
         (100, True), full_queue_decision(101, 100, 1, [100]))

    # accept() drain, retries, penalties
    case("AC01", "accept", "fee below required stops drain",
         ("stop", 10, None), accept_step(255, 256, "applied", 10))
    case("AC02", "accept", "fee at required level applies",
         ("apply", 10, None), accept_step(256, 256, "applied", 10))
    case("AC03", "accept", "tef failure drops with dropPenalty",
         ("drop", 10, "dropPenalty"), accept_step(512, 256, "tef", 10))
    case("AC05", "accept", "ter failure keeps tx, decrements retries",
         ("keep", 9, None), accept_step(512, 256, "ter", 10))
    case("AC06", "accept", "retries exhausted drops with retryPenalty",
         ("drop", 0, "retryPenalty"), accept_step(512, 256, "ter", 0))
    case("AC07", "accept", "retryPenalty caps remaining retries to 1",
         ("keep", 1, None), accept_step(512, 256, "ter", 10, True))
    case("AC09", "accept", "near-full dropPenalty drops ticket itself",
         "drop-self", near_full_drop(True, 3, 1900, 2000, True))
    case("AC10", "accept", "near-full dropPenalty drops account tail",
         "drop-last-of-account", near_full_drop(True, 3, 1900, 2000, False))

    # Expiry in processClosedLedger
    case("EX01", "expiry", "LastLedgerSequence passed erases, dropPenalty",
         ("erase", "dropPenalty"), expiry(100, 100))
    case("EX02", "expiry", "LastLedgerSequence in future keeps tx",
         ("keep", None), expiry(101, 100))

    # Setup clamping and config clamps
    case("CF01", "config", "defaults: min 32 target 256 no maximum",
         (32, 256, None, 32), fee_metrics_setup(32, 256, None))
    case("CF02", "config", "standalone minimum 1000 raises target",
         (1000, 1000, None, 1000), fee_metrics_setup(32, 256, None, True))
    case("CF04", "config", "consensus percents clamped to ranges",
         (1000, 100), clamp_config(5000, 250))


def main():
    build()
    passed = sum(1 for c in CASES if c["pass"])
    canonical = json.dumps(CASES, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    for c in CASES:
        print(f"{c['id']} {c['stage']} {'PASS' if c['pass'] else 'FAIL'} "
              f"expected={c['expected']} observed={c['observed']}")
    print(f"passed {passed}/{len(CASES)}")
    print(f"digest_sha256 {digest}")
    if len(sys.argv) > 1:
        out = {"cases": CASES, "passed": passed, "total": len(CASES),
               "digest_sha256": digest,
               "model": "synthetic; does not execute postfiatd"}
        with open(sys.argv[1], "w") as f:
            json.dump(out, f, indent=2, sort_keys=True)
            f.write("\n")
    return 0 if passed == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
