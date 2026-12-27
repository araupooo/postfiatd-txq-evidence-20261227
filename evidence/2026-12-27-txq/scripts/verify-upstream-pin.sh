#!/bin/sh
# Verify a read-only upstream checkout matches the pinned commit
# 0085a1ff885d6a446369cf73a4430f75af22be55 (postfiatorg/postfiatd)
# by file digest and by the exact anchor lines cited in REPORT.md.
# Usage: verify-upstream-pin.sh [upstream-dir]   (or UPSTREAM_DIR env)
# This script only reads text files; it never executes upstream code
# and never runs git inside the upstream tree.
set -eu
UP="${1:-${UPSTREAM_DIR:-}}"
if [ -z "$UP" ] || [ ! -d "$UP" ]; then
  echo "FAIL upstream dir not given or missing: '$UP'" >&2
  exit 1
fi
fail=0
check_hash() {
  actual=$(sha256sum "$UP/$2" | awk '{print $1}')
  if [ "$actual" = "$1" ]; then
    echo "PASS sha256 $2 $actual"
  else
    echo "FAIL sha256 $2 expected $1 got $actual"
    fail=1
  fi
}
check_line() { # file line-number fixed-string
  text=$(sed -n "${2}p" "$UP/$1")
  case "$text" in
    *"$3"*) echo "PASS anchor $1:$2 $3" ;;
    *) echo "FAIL anchor $1:$2 expected containing '$3' got '$text'"; fail=1 ;;
  esac
}
check_hash e764bd3e2a63b404397dc2bc66642f283605e69290915a2f24e62c615a0d4fed src/xrpld/app/misc/TxQ.h
check_hash 3f4c116488fc7d1e16b7f8c0ffbf92bfff33b778a7b3023fa2fc75783aecf297 src/xrpld/app/misc/detail/TxQ.cpp
check_hash e5bde6a61e965e1485b523612ec0d1ea420a0f699ce07780da604fad6b205037 src/test/app/TxQ_test.cpp
check_line src/xrpld/app/misc/TxQ.h 64 "baseLevel{256}"
check_line src/xrpld/app/misc/TxQ.h 81 "ledgersInQueue = 20"
check_line src/xrpld/app/misc/TxQ.h 87 "queueSizeMin = 2000"
check_line src/xrpld/app/misc/TxQ.h 97 "retrySequencePercent = 25"
check_line src/xrpld/app/misc/TxQ.h 100 "minimumEscalationMultiplier = baseLevel * 500"
check_line src/xrpld/app/misc/TxQ.h 148 "maximumTxnPerAccount = 10"
check_line src/xrpld/app/misc/TxQ.h 580 "retriesAllowed = 10"
check_line src/xrpld/app/misc/TxQ.h 653 "operator()(MaybeTx const& lhs, MaybeTx const& rhs) const"
check_line src/xrpld/app/misc/detail/TxQ.cpp 84 "TxQ::FeeMetrics::update("
check_line src/xrpld/app/misc/detail/TxQ.cpp 173 "TxQ::FeeMetrics::scaleFeeLevel"
check_line src/xrpld/app/misc/detail/TxQ.cpp 234 "TxQ::FeeMetrics::escalatedSeriesFeeLevel("
check_line src/xrpld/app/misc/detail/TxQ.cpp 384 "TxQ::canBeHeld("
check_line src/xrpld/app/misc/detail/TxQ.cpp 913 "feeLevelPaid > requiredRetryLevel"
check_line src/xrpld/app/misc/detail/TxQ.cpp 1293 "feeLevelPaid > endEffectiveFeeLevel"
check_line src/xrpld/app/misc/detail/TxQ.cpp 1350 "return {terQUEUED, false}"
check_line src/xrpld/app/misc/detail/TxQ.cpp 1366 "TxQ::processClosedLedger"
check_line src/xrpld/app/misc/detail/TxQ.cpp 1435 "TxQ::accept(Application& app, OpenView& view)"
check_line src/xrpld/app/misc/detail/TxQ.cpp 1513 "retriesRemaining = 1"
check_line src/xrpld/app/misc/detail/TxQ.cpp 1669 "TxQ::getRequiredFeeLevel("
if [ "$fail" -ne 0 ]; then
  echo "PIN VERIFICATION FAILED"
  exit 1
fi
echo "PIN VERIFICATION PASSED commit 0085a1ff885d6a446369cf73a4430f75af22be55"
