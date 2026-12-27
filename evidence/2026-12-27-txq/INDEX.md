# Case index: TxQ transaction queue synthetic model

Passed 60/60. Digest (SHA-256, full): `8247194ea7c29ad845349551358d6a1fe33f08d4e36c73110953f343fd5ec440`.
Model does not execute postfiatd; see REPORT.md method and limitations.

| ID | Stage | Case | Expected | Observed | Result |
|---|---|---|---|---|---|
| FL01 | fee-level | fee equals base fee | `256` | `256` | PASS |
| FL02 | fee-level | fee double base fee | `512` | `512` | PASS |
| FL04 | fee-level | zero effective fee paid | `0` | `0` | PASS |
| FL06 | fee-level | huge fee saturates at u64 max | `18446744073709551615` | `18446744073709551615` | PASS |
| FE02 | escalation | current equals target, no escalation | `256` | `256` | PASS |
| FE03 | escalation | one over target 256 | `129001` | `129001` | PASS |
| FE04 | escalation | double target quadruples multiplier | `512000` | `512000` | PASS |
| FE05 | escalation | triple target, nine times multiplier | `1152000` | `1152000` | PASS |
| FE06 | escalation | minimum target 32, one over | `136125` | `136125` | PASS |
| ES03 | series | sum of first squares at 0x1FFFFF | `(True, 3074455146595352576)` | `(True, 3074455146595352576)` | PASS |
| ES04 | series | sum of first squares overflow at 0x200000 | `(False, 18446744073709551615)` | `(False, 18446744073709551615)` | PASS |
| ES05 | series | series of one over target | `(True, 1210)` | `(True, 1210)` | PASS |
| ES06 | series | series of two accumulates escalating levels | `(True, 2650)` | `(True, 2650)` | PASS |
| ES07 | series | series of three | `(True, 4340)` | `(True, 4340)` | PASS |
| ES08 | series | series reaching overflow bound rejected | `(False, 18446744073709551615)` | `(False, 18446744073709551615)` | PASS |
| FM01 | metrics | empty ledger resets to minimum multiplier | `128000` | `128000` | PASS |
| FM02 | metrics | single base-level fee floored at minimum | `128000` | `128000` | PASS |
| FM03 | metrics | even count averages middle pair | `250000` | `250000` | PASS |
| FM05 | metrics | odd count takes middle element | `200000` | `200000` | PASS |
| FM06 | metrics | slow consensus halves large expectation | `(7500, [])` | `(7500, [])` | PASS |
| FM07 | metrics | slow consensus clamps at minimum | `(32, [])` | `(32, [])` | PASS |
| FM09 | metrics | normal growth: size+20% adopted | `(360, [360])` | `(360, [360])` | PASS |
| FM10 | metrics | normal shrink moves 10% toward recent max | `(486, [360])` | `(486, [360])` | PASS |
| FM12 | metrics | growth capped by maximumTxnInLedger | `(300, [360])` | `(300, [360])` | PASS |
| QL01 | limits | max size floor is queueSizeMin 2000 | `2000` | `2000` | PASS |
| QL02 | limits | max size is 20 ledgers of expected | `5120` | `5120` | PASS |
| QL03 | limits | isFull at exactly max size | `True` | `True` | PASS |
| QL05 | limits | isFull 95 percent threshold | `True` | `True` | PASS |
| QL07 | limits | min processing level when full | `513` | `513` | PASS |
| OR01 | ordering | highest fee first, tie by txID ascending | `[(1024, 255), (512, 2), (512, 16), (256, 0)]` | `[(1024, 255), (512, 2), (512, 16), (256, 0)]` | PASS |
| OR02 | ordering | parent hash xor reorders equal-fee ties | `[(1024, 255), (512, 16), (512, 2), (256, 0)]` | `[(1024, 255), (512, 16), (512, 2), (256, 0)]` | PASS |
| RP01 | replacement | exactly +25% is not enough | `False` | `False` | PASS |
| RP02 | replacement | one level above +25% replaces | `True` | `True` | PASS |
| AD01 | admission | PreviousTxnID never held | `'telCAN_NOT_QUEUE'` | `'telCAN_NOT_QUEUE'` | PASS |
| AD03 | admission | LastLedgerSequence inside buffer | `'telCAN_NOT_QUEUE'` | `'telCAN_NOT_QUEUE'` | PASS |
| AD04 | admission | LastLedgerSequence at buffer edge held | `'tesSUCCESS'` | `'tesSUCCESS'` | PASS |
| AD05 | admission | account at per-account limit 10 | `'telCAN_NOT_QUEUE_FULL'` | `'telCAN_NOT_QUEUE_FULL'` | PASS |
| AD07 | admission | ticket cannot fill sequence gap at limit | `'telCAN_NOT_QUEUE_FULL'` | `'telCAN_NOT_QUEUE_FULL'` | PASS |
| AD08 | admission | gap-filling sequence allowed past limit | `'tesSUCCESS'` | `'tesSUCCESS'` | PASS |
| BL01 | blocker | blocker alone in empty account queue | `'tesSUCCESS'` | `'tesSUCCESS'` | PASS |
| BL02 | blocker | blocker with other queued txs | `'telCAN_NOT_QUEUE_BLOCKS'` | `'telCAN_NOT_QUEUE_BLOCKS'` | PASS |
| BL04 | blocker | non-blocker behind queued blocker | `'telCAN_NOT_QUEUE_BLOCKED'` | `'telCAN_NOT_QUEUE_BLOCKED'` | PASS |
| BL05 | balance | fees in flight reach balance | `'telCAN_NOT_QUEUE_BALANCE'` | `'telCAN_NOT_QUEUE_BALANCE'` | PASS |
| BL06 | balance | fees in flight reach reserve | `'telCAN_NOT_QUEUE_BALANCE'` | `'telCAN_NOT_QUEUE_BALANCE'` | PASS |
| FQ01 | full-queue | higher fee evicts cheapest account tail | `(300, True)` | `(300, True)` | PASS |
| FQ02 | full-queue | lower fee rejected, average protects tail | `(300, False)` | `(300, False)` | PASS |
| FQ03 | full-queue | single-tx tail uses its own level | `(100, True)` | `(100, True)` | PASS |
| AC01 | accept | fee below required stops drain | `('stop', 10, None)` | `('stop', 10, None)` | PASS |
| AC02 | accept | fee at required level applies | `('apply', 10, None)` | `('apply', 10, None)` | PASS |
| AC03 | accept | tef failure drops with dropPenalty | `('drop', 10, 'dropPenalty')` | `('drop', 10, 'dropPenalty')` | PASS |
| AC05 | accept | ter failure keeps tx, decrements retries | `('keep', 9, None)` | `('keep', 9, None)` | PASS |
| AC06 | accept | retries exhausted drops with retryPenalty | `('drop', 0, 'retryPenalty')` | `('drop', 0, 'retryPenalty')` | PASS |
| AC07 | accept | retryPenalty caps remaining retries to 1 | `('keep', 1, None)` | `('keep', 1, None)` | PASS |
| AC09 | accept | near-full dropPenalty drops ticket itself | `'drop-self'` | `'drop-self'` | PASS |
| AC10 | accept | near-full dropPenalty drops account tail | `'drop-last-of-account'` | `'drop-last-of-account'` | PASS |
| EX01 | expiry | LastLedgerSequence passed erases, dropPenalty | `('erase', 'dropPenalty')` | `('erase', 'dropPenalty')` | PASS |
| EX02 | expiry | LastLedgerSequence in future keeps tx | `('keep', None)` | `('keep', None)` | PASS |
| CF01 | config | defaults: min 32 target 256 no maximum | `(32, 256, None, 32)` | `(32, 256, None, 32)` | PASS |
| CF02 | config | standalone minimum 1000 raises target | `(1000, 1000, None, 1000)` | `(1000, 1000, None, 1000)` | PASS |
| CF04 | config | consensus percents clamped to ranges | `(1000, 100)` | `(1000, 100)` | PASS |
