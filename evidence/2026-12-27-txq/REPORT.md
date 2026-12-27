# postfiatd TxQ transaction queue: fee escalation, queue limits, ordering, retries

Pinned upstream: `postfiatorg/postfiatd` commit
`0085a1ff885d6a446369cf73a4430f75af22be55`. All citations below are
`path:line` in that pinned tree, verified by line number against the
local read-only checkout (see `scripts/verify-upstream-pin.sh`, which
checks file digests and anchor lines and executes no upstream code).
No upstream code is included in this repository.

## Method and limitations

`harness/model.py` is a stdlib-Python synthetic decision model: it
re-implements the queue arithmetic and branch rules read from the pinned
text and checks 60 fixed cases (INDEX.md). It does **not** execute
postfiatd. Ledger contents, account state, preflight/preclaim results and
transactor outcomes (`applied`/`tef`/`tem`/`ter`) are model inputs, not
measurements of a running node. Where the upstream uses 64-bit `mulDiv`
with saturation, the model floors and caps at `2^64-1`. The recent-count
circular buffer is modelled as a plain list (capacity `ledgersInQueue`
not enforced); no case depends on eviction from that buffer. Passed
60/60; full SHA-256 digest of the canonical case results:
`8247194ea7c29ad845349551358d6a1fe33f08d4e36c73110953f343fd5ec440`
(unedited output in `logs/harness.log` and `logs/harness.json`).

## 1. Fee levels and escalation

- Reference fee level `baseLevel = 256`
  (`src/xrpld/app/misc/TxQ.h:64`). A transaction's fee level is
  `mulDiv(effectiveFeePaid, baseLevel, baseFee)`, saturating at u64 max,
  and 0 when the effective fee or base fee is non-positive
  (`src/xrpld/app/misc/detail/TxQ.cpp:39`, `:56`, `:62`). Cases FL01,
  FL02, FL04, FL06.
- Queue overview: once enough transactions are in the open ledger the
  required fee jumps and then grows exponentially; underpaying
  transactions queue highest-fee-first and drain in fee order when a new
  ledger validates (`src/xrpld/app/misc/TxQ.h:44`).
- Defaults (`TxQ::Setup`, `src/xrpld/app/misc/TxQ.h:69`):
  `ledgersInQueue = 20` (`:81`), `queueSizeMin = 2000` (`:87`),
  `retrySequencePercent = 25` (`:97`),
  `minimumEscalationMultiplier = baseLevel * 500 = 128000` (`:100`),
  `minimumTxnInLedger = 32` (`:103`),
  `minimumTxnInLedgerSA = 1000` (`:106`), `targetTxnInLedger = 256`
  (`:109`), optional `maximumTxnInLedger` (`:120`),
  `normalConsensusIncreasePercent = 20` (`:132`),
  `slowConsensusDecreasePercent = 50` (`:146`),
  `maximumTxnPerAccount = 10` (`:148`),
  `minimumLastLedgerBuffer = 2` (`:155`).
- Required level (`getRequiredFeeLevel`,
  `src/xrpld/app/misc/detail/TxQ.cpp:1669`) is exactly
  `FeeMetrics::scaleFeeLevel` (`:173`): `baseLevel` while
  `current <= target`, else `multiplier * current^2 / target^2`
  (quadratic). At target 256 / multiplier 128000: current 256 → 256,
  257 → 129001, 512 → 512000, 768 → 1152000. Cases FE02–FE06.
- Series rescue (`escalatedSeriesFeeLevel`,
  `src/xrpld/app/misc/detail/TxQ.cpp:234`; declared
  `src/xrpld/app/misc/TxQ.h:502`): total required level for a same-account
  series is `multiplier * (S(last) - S(current-1)) / target^2` where
  `S(x) = x(x+1)(2x+1)/6` (`sumOfFirstSquares`, `:197`); `x >= 2^21`
  reports overflow and the caller rejects with `telINSUF_FEE_P`
  (`:541`, `:547`). Cases ES03–ES08. `tryClearAccountQueueUpThruTx`
  (`:518`) applies the queued series plus the new transaction only when
  the summed paid levels reach that total (`:552`, `:559`), consuming a
  retry per attempted queued transaction (`:570`); the heuristic gate in
  `apply` additionally requires sequence-based, account already queued,
  first queued entry never retried, and both paid and required levels
  above the escalated floor (`:1199`).
- `FeeMetrics::update` (`src/xrpld/app/misc/detail/TxQ.cpp:84`) runs per
  closed ledger. Multiplier: empty ledger resets to the minimum;
  otherwise the median fee level of the closed ledger,
  `(levels[n/2] + levels[(n-1)/2] + 1) / 2`, floored at the minimum
  (`:152`, `:160`–`:164`). Cases FM01–FM03, FM05.
  `txnsExpected`: slow consensus (`timeLeap`) clamps
  `size * (100-50)/100` between the minimum and
  `max(expected * 50/100, minimum)` and clears recent counts; normal
  consensus, when `size > expected` or `size > target`, pushes
  `size * 120/100`, adopts the recent maximum if it is at least the
  current expectation, otherwise moves 10% of the way down
  (`(expected*9 + max)/10`), capped by `maximumTxnInLedger` when set.
  Cases FM06, FM07, FM09, FM10, FM12.
- `FeeMetrics` construction clamps: standalone minimum 1000 replaces 32,
  target is raised to at least the minimum, maximum is raised to at
  least the target (`src/xrpld/app/misc/TxQ.h:402`–`:418`). Cases
  CF01, CF02. Config (`setup_TxQ`,
  `src/xrpld/app/misc/detail/TxQ.cpp:1915`) reads the
  `transaction_queue` section (`ledgers_in_queue`, `minimum_queue_size`,
  `retry_sequence_percent`, `minimum_escalation_multiplier`,
  `minimum_txn_in_ledger`, `minimum_txn_in_ledger_standalone`,
  `target_txn_in_ledger`, `maximum_txn_in_ledger`,
  `normal_consensus_increase_percent` clamped to 0–1000,
  `slow_consensus_decrease_percent` clamped to 0–100,
  `maximum_txn_per_account`, `minimum_last_ledger_buffer`); a maximum
  below either minimum throws. Case CF04.

## 2. Queue limits and admission

- Maximum queue size is recomputed in `processClosedLedger`
  (`src/xrpld/app/misc/detail/TxQ.cpp:1366`) as
  `max(txnsExpected * ledgersInQueue, queueSizeMin)` when not in
  `timeLeap` (`:1376`); before first computation it is unset and the
  queue is never full (`isFull`, `:376`; `maxSize_`,
  `src/xrpld/app/misc/TxQ.h:789`). Cases QL01–QL03, QL05.
- Metrics (`getMetrics`, `src/xrpld/app/misc/detail/TxQ.cpp:1778`):
  `minProcessingFeeLevel` is lowest queued level + 1 when full, else
  `baseLevel` (`:1792`); `openLedgerFeeLevel` is `scaleFeeLevel`
  (`:1794`). Case QL07.
- `apply` (`src/xrpld/app/misc/detail/TxQ.cpp:729`) order: preflight
  must return `tesSUCCESS` (`:744`); direct apply when the paid level
  reaches the required level (`tryDirectApply`, `:1678`, fee check
  `:1711`); missing account → `terNO_ACCOUNT` (`:764`); ticket not in
  ledger → `tefNO_TICKET` / `terPRE_TICKET` (`:775`, `:779`); blocker and
  replacement checks; sequence validity (`tefPAST_SEQ`, `terPRE_SEQ`,
  `:954`, `:956`); balance guard; preclaim must be likely to claim a fee
  (`:1169`); optional series rescue; `canBeHeld`; full-queue eviction;
  finally queue with `tapRETRY` cleared (`:1337`) and return
  `{terQUEUED, false}` (`:1350`).
- `canBeHeld` (`src/xrpld/app/misc/detail/TxQ.cpp:384`):
  `PreviousTxnID`, `AccountTxnID` or `tapFAIL_HARD` → `telCAN_NOT_QUEUE`
  (`:399`); `LastLedgerSequence < ledgerSeq + minimumLastLedgerBuffer`
  → `telCAN_NOT_QUEUE` (`:408`); account not queued, replacement, or
  below `maximumTxnPerAccount` → held (`:412`, `:421`); at the
  per-account limit only a sequence transaction filling the first
  sequence gap with a following sequence transaction is held, tickets
  never fill a sequence gap (`:430`, `:436`, `:446`). Cases AD01,
  AD03–AD05, AD07, AD08.
- Blockers: a blocker may queue only alone or replacing the lone queued
  entry, else `telCAN_NOT_QUEUE_BLOCKS` (`:837`, `:846`, `:854`); a
  non-blocker behind a queued blocker gets `telCAN_NOT_QUEUE_BLOCKED`
  (`:889`, `:892`). Cases BL01, BL02, BL04.
- Balance guard: summed fees in flight reaching the balance, or
  reaching the account reserve when reserve > 10× base fee, →
  `telCAN_NOT_QUEUE_BALANCE` (`:1118`, `:1124`). Cases BL05, BL06.
- Full queue (`:1243`): when full and not replacing, the candidate must
  beat the effective level of the account owning the cheapest queued
  transaction — that account's average level, or the tail level itself
  when the tail is above the candidate or the account has one entry
  (`:1269`, `:1293`). Winning evicts that account's last queued
  transaction (`:1306`); losing returns `telCAN_NOT_QUEUE_FULL`
  (`:1313`), as does a queue filled entirely by the candidate's own
  account (`:1262`). Cases FQ01–FQ03.
- Replacement (same account, same SeqProxy): paid level must be
  strictly greater than `increase(queuedLevel, retrySequencePercent)`
  = queued × 125/100 floored, else `telCAN_NOT_QUEUE_FEE` (`:906`,
  `:913`, `:928`). Exactly +25% (512 → 640) fails; 641 replaces. Cases
  RP01, RP02.

## 3. Ordering

- `byFee_` is an intrusive multiset ordered by `OrderCandidates`
  (`src/xrpld/app/misc/TxQ.h:631`, comparator `:653`): fee level
  descending, ties by `(txID xor parentHashComp)` ascending, where
  `parentHashComp` is the open ledger's parent hash — deterministic but
  unpredictable, so validators build similar queues (`:637`–`:650`).
  `accept` rebuilds `byFee_` under the new parent hash after draining,
  reordering equal-fee entries (`src/xrpld/app/misc/detail/TxQ.cpp:1578`).
  Cases OR01, OR02. Per-account entries are keyed by SeqProxy in a map
  (`TxQAccount`, `src/xrpld/app/misc/TxQ.h:665`), so sequence entries
  apply in sequence order while tickets may apply in any order
  (asserted in `eraseAndAdvance`,
  `src/xrpld/app/misc/detail/TxQ.cpp:479`).

## 4. Drain, retries and penalties

- `accept` (`src/xrpld/app/misc/detail/TxQ.cpp:1435`) walks `byFee_`
  from highest fee: sequence entries that are not first for their
  account are skipped (`:1453`); the first candidate whose paid level
  is below the (rising) required level stops the drain (`:1473`,
  break at `:1564`). Cases AC01, AC02.
- Newly queued transactions start with `retriesAllowed = 10`
  (`src/xrpld/app/misc/TxQ.h:580`, set at
  `src/xrpld/app/misc/detail/TxQ.cpp:291`). On a failed apply in
  `accept`: `tef`/`tem` results, or `retriesRemaining <= 0`, drop the
  transaction (`:1491`); exhaustion sets the account `retryPenalty`
  (`:1497`), other drops set `dropPenalty` (`:1499`). A retryable
  (`ter`) failure keeps the transaction and decrements retries, except
  under `retryPenalty` remaining retries above 2 are cut to 1
  (`:1512`, `:1513`, `:1515`) — the header states penalised accounts
  get at most 2 further attempts (`src/xrpld/app/misc/TxQ.h:681`).
  Cases AC03, AC05–AC07.
- Near-full shedding: if the account has `dropPenalty`, more than one
  queued transaction, and the queue is at least 95% full (`isFull<95>`,
  `:1518`), a failed ticketed transaction is dropped itself, otherwise
  the account's last queued transaction is dropped (`:1524`, `:1552`).
  Cases AC09, AC10.
- Expiry: `processClosedLedger` erases queued transactions whose
  `LastLedgerSequence <= ledgerSeq` and marks the account
  `dropPenalty` (`:1382`, `:1384`), then removes empty account objects
  (`:1395`). Cases EX01, EX02.
- `TxDetails` exposes `retriesRemaining`, the preflight result and the
  last apply result per queued transaction
  (`src/xrpld/app/misc/TxQ.h:190`, `:233`); `lastResult` is never
  `tec`/`tef`/`tem`/`tesSUCCESS` because those leave the queue (`:249`).

## 5. Upstream test coverage (read, not executed)

`src/test/app/TxQ_test.cpp` (5070 lines) contains `testQueueSeq`
(`:145`), `testQueueTicket` (`:363`), `testLastLedgerSeq` (`:714`),
`testQueuedTxFails` (`:966`), `testMaximum` (`:1573`),
`testBlockersSeq` (`:1784`), `testBlockersTicket` (`:1916`),
`testFullQueueGapFill` (`:2769`) and `testQueueFullDropPenalty`
(`:4521`), run from `run()` (`:5014`). These were read for branch
confirmation only; no upstream test was executed for this record.

## Result

60/60 synthetic cases pass, digest
`8247194ea7c29ad845349551358d6a1fe33f08d4e36c73110953f343fd5ec440`.
The model confirms the pinned arithmetic and branch structure as read;
it is not evidence about a running node's behaviour under load,
consensus timing, or transactor-specific retry outcomes.
