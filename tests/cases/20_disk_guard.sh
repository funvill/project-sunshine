section "disk guard: 90% takes the day frame as usual"
fresh_env; export STUB_DF_PCT=90
capture; rc=$?
check "still succeeds" test "$rc" = 0
check "jpg+json kept" test "$(count 'wide_*Z.jpg')$(count 'wide_*Z.json')" = 11
check "no DISK line below the night limit" bash -c "! grep -q 'DISK ' '$LOG_FILE'"

section "disk guard: 95% skips night frame only"
fresh_env; export STUB_DF_PCT=95 STUB_LUX=1
capture; rc=$?
check "succeeds" test "$rc" = 0
check "day frame kept" test "$(count 'wide_*Z.jpg')" = 1
check "night frame skipped" test "$(count '*_night.*')" = 0
check "skip logged" grep -q 'DISK 95% >= 95%: skipping night frame' "$LOG_FILE"

section "disk guard: 90% still takes the night frame"
fresh_env; export STUB_DF_PCT=90 STUB_LUX=1
capture
check "night jpg present" test "$(count '*_night.jpg')" = 1

section "disk guard: nearly full skips everything"
fresh_env; export STUB_DF_PCT=99 STUB_DF_FREE_MB=50
capture; rc=$?
check "exits non-zero" test "$rc" != 0
check "nothing captured" test -z "$(frames)"
check "logged" grep -q 'SKIPPED: disk full' "$LOG_FILE"

# Space is shed in order of importance (2026-11-29): the second camera first, then the sunset
# bracket, then the night frame, then everything. cm4wide's 5-minute and dense frames, the
# five-year series, go on to the end.
section "disk guard: a low-priority camera stops at DISK_SKIP_LOW_PCT"
fresh_env; export STUB_DF_PCT=50 LOW_PRIORITY_CAMERA=1
capture; rc=$?
check "exits 0 (not a failure)" test "$rc" = 0
check "nothing captured" test -z "$(frames)"
check "no camera call" bash -c "! grep -q -- '-o ' '$STUB_CALLS'"
check "logged" grep -q 'DISK 50% >= 50%: low-priority camera, nothing captured' "$LOG_FILE"
check "not counted as a failure" bash -c "! grep -q FAILED '$LOG_FILE'"

section "disk guard: a low-priority camera below the limit captures"
fresh_env; export STUB_DF_PCT=49 LOW_PRIORITY_CAMERA=1
capture
check "frame taken" test "$(count 'wide_*Z.jpg')" = 1

section "disk guard: the main camera carries on at the low-priority limit"
fresh_env; export STUB_DF_PCT=60; unset LOW_PRIORITY_CAMERA
capture
check "frame taken" test "$(count 'wide_*Z.jpg')" = 1

section "disk guard: the low-priority limit is a setting"
fresh_env; export STUB_DF_PCT=60 LOW_PRIORITY_CAMERA=1 DISK_SKIP_LOW_PCT=70
capture
check "frame taken" test "$(count 'wide_*Z.jpg')" = 1
unset LOW_PRIORITY_CAMERA DISK_SKIP_LOW_PCT STUB_DF_PCT
