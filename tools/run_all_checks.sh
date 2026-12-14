#!/usr/bin/env bash
# Run every check (Sessions 1-11) and capture outputs into evidence/.
set -u
cd "$(dirname "$0")/.."
mkdir -p evidence
status=0
python3 tools/derive_oracle.py > evidence/oracle_derivation.txt 2>&1 || status=1
python3 tools/derive_ch02_oracle.py --check > evidence/ch02_oracle_check.txt 2>&1 || status=1
python3 tools/derive_ch03_oracle.py --check > evidence/ch03_oracle_check.txt 2>&1 || status=1
python3 tools/derive_ch04_oracle.py --check > evidence/ch04_oracle_check.txt 2>&1 || status=1
python3 tools/derive_ch05_oracle.py --check > evidence/ch05_oracle_check.txt 2>&1 || status=1
python3 tools/derive_ch06_oracle.py --check > evidence/ch06_oracle_check.txt 2>&1 || status=1
python3 tools/derive_ch07_oracle.py --check > evidence/ch07_oracle_check.txt 2>&1 || status=1
python3 tools/derive_ch08_oracle.py --check > evidence/ch08_oracle_check.txt 2>&1 || status=1
python3 tools/derive_ch09_oracle.py --check > evidence/ch09_oracle_check.txt 2>&1 || status=1
python3 tools/derive_ch10_oracle.py --check > evidence/ch10_oracle_check.txt 2>&1 || status=1
PYTHONPATH=src python3 tools/derive_ch11_oracle.py --check > evidence/ch11_oracle_check.txt 2>&1 || status=1
PYTHONPATH=src python3 tools/derive_ch12_oracle.py --check > evidence/ch12_oracle_check.txt 2>&1 || status=1
PYTHONPATH=src python3 tools/derive_ch13_oracle.py --check > evidence/ch13_oracle_check.txt 2>&1 || status=1
PYTHONPATH=src python3 tools/derive_ch14_oracle.py --check > evidence/ch14_oracle_check.txt 2>&1 || status=1
PYTHONPATH=src python3 tools/derive_ch15_oracle.py --check > evidence/ch15_oracle_check.txt 2>&1 || status=1
python3 tools/derive_part3_exam_oracle.py --check > evidence/part3_exam_oracle_check.txt 2>&1 || status=1
python3 tools/derive_ch16_oracle.py --check > evidence/ch16_oracle_check.txt 2>&1 || status=1
python3 tools/derive_ch17_oracle.py --check > evidence/ch17_oracle_check.txt 2>&1 || status=1
python3 tools/derive_ch18_oracle.py --check > evidence/ch18_oracle_check.txt 2>&1 || status=1
python3 tools/derive_ch19_oracle.py --check > evidence/ch19_oracle_check.txt 2>&1 || status=1
python3 starter.py > evidence/starter.txt 2>&1 || status=1
python3 labs/advanced_interaction.py > evidence/advanced_interaction.txt 2>&1 || status=1
python3 tools/hidden_case_generator.py --seed 2026 > evidence/hidden_case_generator.txt 2>&1 || status=1
python3 tools/assemble_chapter.py ch01 manuscript/part1/ch01_opening_bridge.md > evidence/assemble_ch01.txt 2>&1 || status=1
python3 tools/assemble_chapter.py ch02 manuscript/part1/ch02_two_clocks.md > evidence/assemble_ch02.txt 2>&1 || status=1
python3 tools/assemble_chapter.py ch03 manuscript/part1/ch03_daily_risk_sheet.md > evidence/assemble_ch03.txt 2>&1 || status=1
python3 tools/assemble_chapter.py ch04 manuscript/part1/ch04_what_counts_as_a_walk.md > evidence/assemble_ch04.txt 2>&1 || status=1
python3 tools/assemble_chapter.py ch05 manuscript/part1/ch05_close_calendar.md > evidence/assemble_ch05.txt 2>&1 || status=1
python3 tools/assemble_chapter.py part1_exam manuscript/part1/part1_examination.md > evidence/assemble_part1_exam.txt 2>&1 || status=1
mkdir -p manuscript/part2
python3 tools/assemble_chapter.py ch06 manuscript/part2/ch06_positions_and_cash_flows.md > evidence/assemble_ch06.txt 2>&1 || status=1
python3 tools/assemble_chapter.py ch07 manuscript/part2/ch07_curves_and_scenarios.md > evidence/assemble_ch07.txt 2>&1 || status=1
python3 tools/assemble_chapter.py ch08 manuscript/part2/ch08_behavioural_assumptions.md > evidence/assemble_ch08.txt 2>&1 || status=1
python3 tools/assemble_chapter.py ch09 manuscript/part2/ch09_earnings_exposure_engine.md > evidence/assemble_ch09.txt 2>&1 || status=1
python3 tools/assemble_chapter.py ch10 manuscript/part2/ch10_economic_value_sensitivity.md > evidence/assemble_ch10.txt 2>&1 || status=1
python3 tools/assemble_chapter.py part2_exam manuscript/part2/part2_examination.md > evidence/assemble_part2_exam.txt 2>&1 || status=1
mkdir -p manuscript/part3
python3 tools/assemble_chapter.py ch11 manuscript/part3/ch11_snapshot_lineage.md > evidence/assemble_ch11.txt 2>&1 || status=1
python3 tools/assemble_chapter.py ch12 manuscript/part3/ch12_exact_bridge_arithmetic.md > evidence/assemble_ch12.txt 2>&1 || status=1
python3 tools/assemble_chapter.py ch13 manuscript/part3/ch13_counterfactual_reruns.md > evidence/assemble_ch13.txt 2>&1 || status=1
python3 tools/assemble_chapter.py ch14 manuscript/part3/ch14_interactions_and_ordering.md > evidence/assemble_ch14.txt 2>&1 || status=1
python3 tools/assemble_chapter.py ch15 manuscript/part3/ch15_aggregation_traps.md > evidence/assemble_ch15.txt 2>&1 || status=1
python3 tools/assemble_chapter.py part3_exam manuscript/part3/part3_examination.md > evidence/assemble_part3_exam.txt 2>&1 || status=1
mkdir -p manuscript/part4
python3 tools/assemble_chapter.py ch16 manuscript/part4/ch16_baselines_for_anomaly_detection.md > evidence/assemble_ch16.txt 2>&1 || status=1
python3 tools/assemble_chapter.py ch17 manuscript/part4/ch17_desk_triage.md > evidence/assemble_ch17.txt 2>&1 || status=1
python3 tools/assemble_chapter.py ch18 manuscript/part4/ch18_root_cause_evidence.md > evidence/assemble_ch18.txt 2>&1 || status=1
python3 tools/assemble_chapter.py ch19 manuscript/part4/ch19_data_revision_and_restatement.md > evidence/assemble_ch19.txt 2>&1 || status=1
if grep -l "@@RUN" manuscript/part*/*.md > /dev/null 2>&1; then echo "UNEXECUTED @@RUN MARKER" | tee -a evidence/assemble_guard.txt; status=1; fi
if grep -n "Traceback" manuscript/part*/*.md > /dev/null 2>&1; then echo "TRACEBACK IN MANUSCRIPT" | tee -a evidence/assemble_guard.txt; status=1; fi
python3 -m pytest -v > evidence/pytest.txt 2>&1 || status=1
python3 tools/sql_oracle_check.py > evidence/sql_check.txt 2>&1 || status=1
{ for f in walk_closed walk_open; do echo "### $ PYTHONPATH=src python3 -m irr_walk walk data/opening_case/$f.json --trace --json"; PYTHONPATH=src python3 -m irr_walk walk data/opening_case/$f.json --trace --json; echo "exit=$?"; echo; done
  echo "### $ PYTHONPATH=src python3 -m irr_walk dual-metric data/opening_case/dual_metric_fixture.json"; PYTHONPATH=src python3 -m irr_walk dual-metric data/opening_case/dual_metric_fixture.json; echo "exit=$?"; echo
  echo "### $ PYTHONPATH=src python3 -m irr_walk lab1 100 0.04 120 0.05"; PYTHONPATH=src python3 -m irr_walk lab1 100 0.04 120 0.05; echo "exit=$?"; echo; echo "### $ PYTHONPATH=src python3 -m irr_walk route data/hidden_case/author_case_packet.json --suppress-group-alert"; PYTHONPATH=src python3 -m irr_walk route data/hidden_case/author_case_packet.json --suppress-group-alert; echo "exit=$?"; } > evidence/cli_run.txt 2>&1 || status=1
( F=data/ch02/two_clocks_fixture.json
  for args in "$F" "$F --calendar" "$F --flows" "$F --slide 3,6,12,18,24,36" "$F --compare 2027-01-31:CRV-20270131" "$F --compare 2027-01-31:CRV-20270131-STEEP" "data/ch02/sign_split_fixture.json" "data/ch02/mutual_fix_end_fixture.json" "data/ch02/cross_border_act360_fixture.json"; do
    echo "### $ PYTHONPATH=src python3 -m irr_walk two-clocks $args"; PYTHONPATH=src python3 -m irr_walk two-clocks $args; e=$?; echo "exit=$e"; [ $e -eq 0 ] || exit 1; echo; done
  echo "### expected rejection: $ PYTHONPATH=src python3 -m irr_walk two-clocks $F --date 2027-01-31"; PYTHONPATH=src python3 -m irr_walk two-clocks $F --date 2027-01-31; e=$?; echo "exit=$e"; [ $e -eq 2 ] || exit 1; echo
  for p in margin-identity discounted-earnings carry boundary cash-vs-accrual reset-vs-maturity mutual-beta translate-trap term-funding-sweep durations key-answers; do
    echo "### $ PYTHONPATH=src python3 labs/ch02_two_clocks.py $p"; PYTHONPATH=src python3 labs/ch02_two_clocks.py $p || exit 1; echo; done
) > evidence/cli_run_ch02.txt 2>&1 || status=1
( S=data/ch03/daily_risk_sheet.csv
  for args in "$S" "$S --card R01" "$S --card R07" "$S --card R11" "$S --card R17" "$S --compare R12:R05" "$S --compare R01:R15" "$S --compare R01:R17" "$S --compare R14:R06 --allow-model-change" "$S --fx-bridge R13:R07" "$S --exec data/ch03/executive_report.csv" "--conference data/ch03/conference_case.csv" "$S --convert 0.0025:decimal:bp" "$S --convert 0.25:pct_points:bp" "$S --convert 25:bp:decimal"; do
    echo "### $ PYTHONPATH=src python3 -m irr_walk risk-sheet $args"; PYTHONPATH=src python3 -m irr_walk risk-sheet $args; e=$?; echo "exit=$e"; [ $e -eq 0 ] || exit 1; echo; done
  for args in "$S --compare R05:R07" "$S --compare R13:R07" "$S --compare R14:R06" "$S --compare R02:R16" "$S --convert 1:bp:mn"; do
    echo "### expected rejection: $ PYTHONPATH=src python3 -m irr_walk risk-sheet $args"; PYTHONPATH=src python3 -m irr_walk risk-sheet $args; e=$?; echo "exit=$e"; [ $e -eq 2 ] || exit 1; echo; done
  for p in units mislabel loss-measures floor exec-report translation naive-mix per-bp ratio conference key-answers; do
    echo "### $ PYTHONPATH=src python3 labs/ch03_risk_sheet.py $p"; PYTHONPATH=src python3 labs/ch03_risk_sheet.py $p || exit 1; echo; done
) > evidence/cli_run_ch03.txt 2>&1 || status=1
( L=data/ch04
  for args in "$L/opening_ledger.json" "$L/opening_ledger.json --pencil" "$L/opening_ledger.json --labels" "$L/opening_ledger.json --hole" "$L/opening_ledger.json --owners" "$L/opening_ledger.json --cohorts" "$L/opening_ledger.json --restatement" "$L/opening_ledger.json --close CLOSE_ORIG" "$L/cancelling_ledger.json --reference $L/opening_ledger.json" "$L/mutual_ledger.json --reported" "$L/cross_border_ledger.json --owners"; do
    echo "### $ PYTHONPATH=src python3 -m irr_walk ledger $args"; PYTHONPATH=src python3 -m irr_walk ledger $args; e=$?; echo "exit=$e"; [ $e -eq 0 ] || exit 1; echo; done
  echo "### expected rejection: $ PYTHONPATH=src python3 -m irr_walk ledger $L/opening_ledger.json --close BOGUS"; PYTHONPATH=src python3 -m irr_walk ledger $L/opening_ledger.json --close BOGUS; e=$?; echo "exit=$e"; [ $e -eq 2 ] || exit 1; echo
  for p in float evidence-ladder cohort restatement owners conference plug sign-flip tolerance key-answers; do
    echo "### $ PYTHONPATH=src python3 labs/ch04_walk_ledger.py $p"; PYTHONPATH=src python3 labs/ch04_walk_ledger.py $p || exit 1; echo; done
) > evidence/cli_run_ch04.txt 2>&1 || status=1
( C=data/ch05
  for args in "$C --prev 2026-12-29" "$C --asof 2026-12-11@2026-12-14T07:15:00" "$C --walk 2026-12-14@2026-12-15T10:00:00" "$C --walk 2026-12-29@2026-12-30T09:00:00" "$C --committee CMT-2" "$C --adjustments" "$C --check" "$C --coverage 2026-12-08,2026-12-14" "$C --timeline 2026-12-08T00:00:00,2026-12-16T00:00:00"; do
    echo "### $ PYTHONPATH=src python3 -m irr_walk close-calendar $args"; PYTHONPATH=src python3 -m irr_walk close-calendar $args; e=$?; echo "exit=$e"; [ $e -eq 0 ] || exit 1; echo; done
  echo "### expected rejection: $ PYTHONPATH=src python3 -m irr_walk close-calendar $C --walk 2026-12-12@2026-12-14T07:00:00"; PYTHONPATH=src python3 -m irr_walk close-calendar $C --walk 2026-12-12@2026-12-14T07:00:00; e=$?; echo "exit=$e"; [ $e -eq 2 ] || exit 1; echo
  echo "### expected rejection (coverage gaps): $ PYTHONPATH=src python3 -m irr_walk close-calendar $C --coverage 2026-12-14,2026-12-24"; PYTHONPATH=src python3 -m irr_walk close-calendar $C --coverage 2026-12-14,2026-12-24; e=$?; echo "exit=$e"; [ $e -eq 2 ] || exit 1; echo
  for p in month friday-monday holiday-gap wrong-clock horizon two-calendars month-end naive-calendar chain key-answers; do
    echo "### $ PYTHONPATH=src python3 labs/ch05_close_calendar.py $p"; PYTHONPATH=src python3 labs/ch05_close_calendar.py $p || exit 1; echo; done
) > evidence/cli_run_ch05.txt 2>&1 || status=1
( P=data/ch06
  for args in "$P --feed $P/opening_balances.csv@2026-12-31" "$P --schedule LN-0001" "$P --schedule LN-0002" "$P --schedule HG-0001" "$P --tape 2027-01-29" "$P --rollforward" "$P --exits" "$P --diff" "$P --pv 2026-12-31" "$P --pv 2027-01-29" "$P --feed $P/closing_balances.csv@2027-01-29"; do
    echo "### $ PYTHONPATH=src python3 -m irr_walk cash-flows $args"; PYTHONPATH=src python3 -m irr_walk cash-flows $args; e=$?; echo "exit=$e"; [ $e -eq 0 ] || exit 1; echo; done
  for args in "$P --events $P/events_double_exit.csv --exits" "$P --feed $P/closing_balances_feed_b.csv@2027-01-29"; do
    echo "### expected rejection: $ PYTHONPATH=src python3 -m irr_walk cash-flows $args"; PYTHONPATH=src python3 -m irr_walk cash-flows $args; e=$?; echo "exit=$e"; [ $e -eq 2 ] || exit 1; echo; done
  for p in amortise identity recast weekend keys revolver hedge exits feed tape pv-schedule rollover mutual cross-border plain key-answers; do
    echo "### $ PYTHONPATH=src python3 labs/ch06_cash_flows.py $p"; PYTHONPATH=src python3 labs/ch06_cash_flows.py $p || exit 1; echo; done
) > evidence/cli_run_ch06.txt 2>&1 || status=1
( K=data/ch07
  for args in "$K --curve CRV-XTS-20270128" "$K --curve CRV-XTS-20270129" "$K --curve CRV-XTR-20270129" "$K --curve CRV-XTS-20270129 --at 2027-10-29" "$K --curve CRV-XTS-20270129 --method linear_zero --at 2027-10-29" "$K --curve CRV-XTS-20270129 --forward 2027-07-29,2028-01-31" "$K --diff CRV-XTS-20270128,CRV-XTS-20270129" "$K --curve CRV-XTS-20270129 --scenario SCN-PAR-UP-200" "$K --curve CRV-XTS-20270129 --scenario SCN-TWIST-STEEP"; do
    echo "### $ PYTHONPATH=src python3 -m irr_walk curves $args"; PYTHONPATH=src python3 -m irr_walk curves $args; e=$?; echo "exit=$e"; [ $e -eq 0 ] || exit 1; echo; done
  echo "### expected rejection: $ PYTHONPATH=src python3 -m irr_walk curves $K --diff CRV-XTS-20270129,CRV-XTR-20270129"; PYTHONPATH=src python3 -m irr_walk curves $K --diff CRV-XTS-20270129,CRV-XTR-20270129; e=$?; echo "exit=$e"; [ $e -eq 2 ] || exit 1; echo
  for p in units two-instruments grid interpolate off-grid as-found repair shock-order parallel-twist diff averages impact two-currencies mutual negative plain key-answers; do
    echo "### $ PYTHONPATH=src python3 labs/ch07_curves.py $p"; PYTHONPATH=src python3 labs/ch07_curves.py $p || exit 1; echo; done
) > evidence/cli_run_ch07.txt 2>&1 || status=1
( B=data/ch08
  for args in "$B --beta ia:2025-06-30,2026-06-30" "$B --beta ia:2025-12-31,2026-06-30" "$B --beta nt:2025-06-30,2026-06-30" "$B --windows ia" "$B --mix 2025-12-31,2026-03-31" "$B --mix 2026-06-30,2027-01-29" "$B --register 2027-01-29" "$B --register 2027-02-01" "$B --run 2027-01-29" "$B --late"; do
    echo "### $ PYTHONPATH=src python3 -m irr_walk behaviour $args"; PYTHONPATH=src python3 -m irr_walk behaviour $args; e=$?; echo "exit=$e"; [ $e -eq 0 ] || exit 1; echo; done
  echo "### expected rejection: $ PYTHONPATH=src python3 -m irr_walk behaviour $B --beta ia:2026-12-31,2027-01-29"; PYTHONPATH=src python3 -m irr_walk behaviour $B --beta ia:2026-12-31,2027-01-29; e=$?; echo "exit=$e"; [ $e -eq 2 ] || exit 1; echo
  for p in observe beta-by-hand lag-vs-partial floor competing prepay separately lineage eme mutual investigation2 plain key-answers; do
    echo "### $ PYTHONPATH=src python3 labs/ch08_behaviour.py $p"; PYTHONPATH=src python3 labs/ch08_behaviour.py $p || exit 1; echo; done
) > evidence/cli_run_ch08.txt 2>&1 || status=1
( E=data/ch09
  for args in "$E --pair PAIR-PAR-UP-200" "$E --pair PAIR-PAR-UP-200 --lines" "$E --pair PAIR-PAR-UP-200 --units" "$E --pair PAIR-PAR-UP-200 --perimeter RETAIL,COMMERCIAL" "$E --pair PAIR-PAR-UP-200 --profile" "$E --pair PAIR-PAR-UP-200 --gap" "$E --pair PAIR-PAR-DN-200" "$E --pair PAIR-TWIST-STEEP" "$E --pair PAIR-SHORT-UP-100" "$E --pair PAIR-IDENTITY" "$E --pair PAIR-IDENTITY-SHAPED" "$E --chain PCM"; do
    echo "### $ PYTHONPATH=src python3 -m irr_walk earnings $args"; PYTHONPATH=src python3 -m irr_walk earnings $args; e=$?; echo "exit=$e"; [ $e -eq 0 ] || exit 1; echo; done
  for args in "$E --pair PAIR-MIXED-PARAMS" "$E --pair PAIR-PAR-UP-200 --ftp ftp_variant_act360.json" "$E --pair PAIR-PAR-UP-200 --ftp ftp_variant_blind.json"; do
    echo "### expected rejection: $ PYTHONPATH=src python3 -m irr_walk earnings $args"; PYTHONPATH=src python3 -m irr_walk earnings $args; e=$?; echo "exit=$e"; [ $e -eq 2 ] || exit 1; echo; done
  for p in one-loan identical same-path which-lines spread-fixing-ftp transfer cancel timing buckets shock-units formal positions-step residual pairs mutual plain key-answers; do
    echo "### $ PYTHONPATH=src python3 labs/ch09_earnings.py $p"; PYTHONPATH=src python3 labs/ch09_earnings.py $p || exit 1; echo; done
) > evidence/cli_run_ch09.txt 2>&1 || status=1
( V=data/ch10
  for args in "$V --schedule" "$V --schedule --behavioural" "$V --rows LN-0005" "$V --bridge" "$V --horizon" "$V --truncate" "$V --flat 0.03" "$V --scenario SCN-PAR-UP-200" "$V --scenario SCN-PAR-UP-200 --behavioural" "$V --decompose SCN-PAR-UP-200" "$V --decompose SCN-PAR-DN-200" "$V --decompose SCN-PAR-UP-200 --behavioural" "$V --decompose SCN-TWIST-STEEP --behavioural --only DP-0002 --beta 0.6" "$V --separation SCN-PAR-UP-200" "$V --separation SCN-TWIST-STEEP" "$V --deposit" "$V --mortgage" "$V --key-rate" "$V --grid=-200,-100,100,200"; do
    echo "### $ PYTHONPATH=src python3 -m irr_walk value $args"; PYTHONPATH=src python3 -m irr_walk value $args; e=$?; echo "exit=$e"; [ $e -eq 0 ] || exit 1; echo; done
  for args in "$V --as-of 2027-01-28" "$V --rows XX-9999"; do
    echo "### expected rejection: $ PYTHONPATH=src python3 -m irr_walk value $args"; PYTHONPATH=src python3 -m irr_walk value $args; e=$?; echo "exit=$e"; [ $e -eq 2 ] || exit 1; echo; done
  echo "### expected rejection: $ PYTHONPATH=src python3 -m irr_walk curves data/ch10/exam --calendar data/ch05 --curve CRV-XTS-20270129"; PYTHONPATH=src python3 -m irr_walk curves data/ch10/exam --calendar data/ch05 --curve CRV-XTS-20270129
  for p in one-flow convention bridge after-horizon discount-only cash-flow-change order separation behaviour deposit-grid mortgage-shock truncation key-rate convexity generic investigation2 mutual plain key-answers; do
    echo "### $ PYTHONPATH=src python3 labs/ch10_value.py $p"; PYTHONPATH=src python3 labs/ch10_value.py $p || exit 1; echo; done
) > evidence/cli_run_ch10.txt 2>&1 || status=1
( L=data/ch11
  for args in "$L" "$L --snapshot 2027-01-28" "$L --join inner" "$L --join left" "$L --join right" "$L --join full" "$L --classify --successors" "$L --audit" "$L --entrants" "$L --inner-view" "$L --uniqueness" "$L --pair rollover --classify --successors" "$L --pair transfer --classify" "$L --pair migration --keymap $L/key_map.csv --classify" "$L --pair migration --keymap $L/key_map.csv --uniqueness" "$L --pair migration --keymap $L/key_map_duplicate.csv --naive-map-join" "$L --feed-b" "$L --pair 2027-01-14,2027-01-15"; do
    echo "### $ PYTHONPATH=src python3 -m irr_walk lineage $args"; PYTHONPATH=src python3 -m irr_walk lineage $args; e=$?; echo "exit=$e"; [ $e -eq 0 ] || exit 1; echo; done
  for args in "$L --unadjusted-maturity" "$L --pair migration" "$L --pair migration --keymap $L/key_map_duplicate.csv" "$L --events6 data/ch06/events_double_exit.csv --pair 2027-01-17,2027-01-19" "$L --pair 2027-01-29,2027-01-28"; do
    echo "### expected rejection: $ PYTHONPATH=src python3 -m irr_walk lineage $args"; PYTHONPATH=src python3 -m irr_walk lineage $args; e=$?; echo "exit=$e"; [ $e -eq 2 ] || exit 1; echo; done
  for p in anatomy key-shapes four-joins inner-loss duplicate-key sunday refinance split merge entrants left-join-trap break-successor feed-b migration fan-out tolerance chain key-answers; do
    echo "### $ PYTHONPATH=src python3 labs/ch11_lineage.py $p"; PYTHONPATH=src python3 labs/ch11_lineage.py $p || exit 1; echo; done
) > evidence/cli_run_ch11.txt 2>&1 || status=1
( B=data/ch12
  for args in "$B" "$B --gate" "$B --classes" "$B --ledger" "$B --csv" "$B --interactions" "$B --oat" "$B --display" "$B --display --pure" "$B --rounded" "$B --rounded --places 0" "$B --telescope" "$B --shapley" "$B --verify" "$B --json" "$B --order CURVES,FX,ASSUMPTIONS,METHOD,POSITIONS" "$B --order METHOD,ASSUMPTIONS,FX,CURVES,POSITIONS --ledger" "$B --value CURVES=CRV-XTS-20270129" "$B --value POSITIONS=2027-01-29,ASSUMPTIONS=2"; do
    echo "### $ PYTHONPATH=src python3 -m irr_walk bridge $args"; PYTHONPATH=src python3 -m irr_walk bridge $args; e=$?; echo "exit=$e"; [ $e -eq 0 ] || exit 1; echo; done
  for args in "$B --drop-successor LN-0101" "$B --gate --drop-successor LN-0101" "$B --order FX,CURVES" "$B --rounded-state 0" "$B --verify --closing-curve CRV-XTS-20270128" "$B --value CURVES=CRV-NOPE"; do
    echo "### expected rejection: $ PYTHONPATH=src python3 -m irr_walk bridge $args"; PYTHONPATH=src python3 -m irr_walk bridge $args; e=$?; echo "exit=$e"; [ $e -eq 2 ] || exit 1; echo; done
  for p in one-position states gate mapping curves fx assumptions orders derivation two-factor conference oat-sum rounding acceptance ledger defects chain hedged-case display key-answers; do
    echo "### $ PYTHONPATH=src python3 labs/ch12_bridge.py $p"; PYTHONPATH=src python3 labs/ch12_bridge.py $p || exit 1; echo; done
) > evidence/cli_run_ch12.txt 2>&1 || status=1
( B=data/ch13
  for args in "$B --manifest opening" "$B --manifest closing" "$B --swap CURVES=CRV-XTS-20270128 --from closing" "$B --swap FX=FXR-XTS-XTR-20270128 --from closing" "$B --swap ASSUMPTIONS=1 --from closing" "$B --swap POSITIONS=2027-01-28 --from closing" "$B --swap CURVES=CRV-XTS-20270129 --from opening --adapter" "$B --bridge" "$B --bridge --order CURVES,METHOD,POSITIONS,FX,ASSUMPTIONS" "$B --truth" "$B --register-beta" "$B --lineage-cutoff 2027-01-29T12:00:00"; do
    echo "### $ PYTHONPATH=src python3 -m irr_walk counterfactual $args"; PYTHONPATH=src python3 -m irr_walk counterfactual $args; e=$?; echo "exit=$e"; [ $e -eq 0 ] || exit 1; echo; done
  for args in "$B --swap CURVES=CRV-XTS-20270129 --from opening" "$B --swap METHOD=1 --from closing" "$B --swap CURVES=CRV-XTS-20270128+CRV-XTS-20270129 --from closing" "$B --swap CODE=x --from closing" "$B --lineage-cutoff 2027-01-29T10:15:00" "$B --lineage-cutoff 2027-01-29T10:45:00" "$B --swap CURVES=CRV-NOPE --from closing"; do
    echo "### expected rejection: $ PYTHONPATH=src python3 -m irr_walk counterfactual $args"; PYTHONPATH=src python3 -m irr_walk counterfactual $args; e=$?; echo "exit=$e"; [ $e -eq 2 ] || exit 1; echo; done
  for p in observed swap-back hybrid-mix hybrid-reader adapter bridge bridge-reordered truth slots acceptance two-slots baseline beta cutoff mismatch reformat repair manifest-file key-answers; do
    echo "### $ PYTHONPATH=src python3 labs/ch13_counterfactual.py $p"; PYTHONPATH=src python3 labs/ch13_counterfactual.py $p || exit 1; echo; done
) > evidence/cli_run_ch13.txt 2>&1 || status=1
( B=data/ch14
  for args in "$B" "$B --oat" "$B --shapley" "$B --dividends" "$B --ranges" "$B --accept" "$B --properties" "$B --game interest3 --accept" "$B --game second --shapley" "$B --game floored --shapley" "$B --game symmetric --properties" "$B --game dummy --properties" "$B --order balance,rate,fx" "$B --regroup balance;rate+fx" "$B --sample 100 --seed 2026" "$B --stop 0.01 --factor balance" "$B --chain" "$B --cost 10" "$B --book" "$B --admissible" "data/part3_exam --game floored --linear --oat --shapley" "data/part3_exam --game on_floor --linear --shapley"; do
    echo "### $ PYTHONPATH=src python3 -m irr_walk interactions $args"; PYTHONPATH=src python3 -m irr_walk interactions $args; e=$?; echo "exit=$e"; [ $e -eq 0 ] || exit 1; echo; done
  for args in "$B --game nope" "$B --order balance,rate"; do
    echo "### expected rejection: $ PYTHONPATH=src python3 -m irr_walk interactions $args"; PYTHONPATH=src python3 -m irr_walk interactions $args; e=$?; echo "exit=$e"; [ $e -eq 2 ] || exit 1; echo; done
  for p in pencil pairs oat additive orders teaching-oracle second average acceptance table symmetry subsets cost regroup desk floor hedged paper book admissible chain sampling stop practicum reproduction mix key-answers; do
    echo "### $ PYTHONPATH=src python3 labs/ch14_interactions.py $p"; PYTHONPATH=src python3 labs/ch14_interactions.py $p || exit 1; echo; done
) > evidence/cli_run_ch14.txt 2>&1 || status=1
( B=data/ch15
  for args in "$B --matrix" "$B --worst" "$B --heat" "$B --bridge" "$B --mix" "$B --manifest" "$B --replay" "$B --tie" "$B --switch 0.10" "$B --switch 0.30" "$B --drill SCN-PAR-DN-200" "$B --offsets SCN-PAR-DN-200" "$B --offsets SCN-PAR-DN-200 --group-trigger 4000" "$B --offsets SCN-PAR-DN-200 --local-trigger 20000" "$B --round SCN-PAR-DN-200 --places 1" "$B --transfer LN-0003:BANK-SOUTH" "$B --route D02" "$B --route D02 --suppress" "$B --score two-level" "$B --manifest --beta 0.30"; do
    echo "### $ PYTHONPATH=src python3 -m irr_walk aggregation $args"; PYTHONPATH=src python3 -m irr_walk aggregation $args; e=$?; echo "exit=$e"; [ $e -eq 0 ] || exit 1; echo; done
  for p in flat entities matrix worst nonadditive switch heat drill offsets bridge lineage rounding mix transfer manifests motionless hidden replay scoring boundary suppress capacity sweep key-answers; do
    echo "### $ PYTHONPATH=src python3 labs/ch15_aggregation.py $p"; PYTHONPATH=src python3 labs/ch15_aggregation.py $p || exit 1; echo; done
) > evidence/cli_run_ch15.txt 2>&1 || status=1
( B=data/ch16
  for args in "$B --summary" "$B --incidents" "$B --calibrate" "$B --alerts" "$B --day 2027-01-29" "$B --day 2027-02-01" "$B --score MTG-FIXED@2027-01-20" "$B --score DEP-SIGHT@2027-01-29" "$B --score DEP-SIGHT@2027-01-29 --pooled" "$B --score BOND-HTM@2027-01-13 --no-floor" "$B --score DEP-TERM@2026-11-02 --ignore-breaks" "$B --comparables SME-LOAN@2026-11-20" "$B --series MTG-GREEN" "$B --score DEP-SIGHT@2026-10-15 --exclude-incidents" "$B --calibrate --window 40"; do
    echo "### $ PYTHONPATH=src python3 -m irr_walk baselines $args"; PYTHONPATH=src python3 -m irr_walk baselines $args; e=$?; echo "exit=$e"; [ $e -eq 0 ] || exit 1; echo; done
  for args in "$B --score NOPE@2027-01-20" "$B --score MTG-GREEN@2026-12-01"; do
    echo "### expected rejection: $ PYTHONPATH=src python3 -m irr_walk baselines $args"; PYTHONPATH=src python3 -m irr_walk baselines $args; e=$?; echo "exit=$e"; [ $e -eq 2 ] || exit 1; echo; done
  for p in fixed lookahead by-hand scale windows masking zero floors seasonal season-test sparse break new-product acceptance chart choose blind retail key-answers; do
    echo "### $ PYTHONPATH=src python3 labs/ch16_baselines.py $p"; PYTHONPATH=src python3 labs/ch16_baselines.py $p || exit 1; echo; done
) > evidence/cli_run_ch16.txt 2>&1 || status=1
( B=data/ch17; L=$(mktemp)
  for args in "$B --feeds 2027-02-01" "$B --feeds 2026-12-15" "$B --day 2027-02-01" "$B --day 2027-02-01 --no-integrity" "$B --day 2026-12-15" "$B --matrix" "$B --queue 2027-02-01" "$B --replay 120" "$B --replay 120 --rank score" "$B --replay 120 --rank materiality" "$B --sweep" "$B --log 2027-02-01" "$B --log 2027-02-01 --write $L" "$B --verify $L"; do
    echo "### $ PYTHONPATH=src python3 -m irr_walk triage $args"; PYTHONPATH=src python3 -m irr_walk triage $args; e=$?; echo "exit=$e"; [ $e -eq 0 ] || exit 1; echo; done
  python3 -c 'import sys; p=sys.argv[1]; lines=open(p).readlines(); lines[1]=lines[1].replace("\"route\": \"LOG\"", "\"route\": \"REVIEW\"", 1); open(p,"w").writelines(lines)' "$L"
  for args in "$B --verify $L" "$B --replay 60 --rank nope" "$B --day 2027-02-01 --set nope=1"; do
    echo "### expected rejection: $ PYTHONPATH=src python3 -m irr_walk triage $args"; PYTHONPATH=src python3 -m irr_walk triage $args; e=$?; echo "exit=$e"; [ $e -eq 2 ] || exit 1; echo; done
  rm -f $L
  for p in morning bands classes matrix explained wrong-event feeds flat acceptance no-integrity escalations queue sweep rankings surge log tamper closure mutual key-answers practicum; do
    echo "### $ PYTHONPATH=src python3 labs/ch17_triage.py $p"; PYTHONPATH=src python3 labs/ch17_triage.py $p || exit 1; echo; done
) > evidence/cli_run_ch17.txt 2>&1 || status=1
( B=data/ch18
  for args in "$B --manifest S-0129" "$B --manifest S-0201" "$B --compare S-0129 S-0201" "$B --compare S-0129 S-0201-STALE" "$B --cohorts S-0129" "$B --cohorts S-0201" "$B --swap S-0129 S-0201 POSITIONS" "$B --swap S-0129 S-0201 CURVES" "$B --swap S-0129 S-0201 BETA" "$B --swap S-0129 S-0201 CODE" "$B --cohort-diff S-0129 S-0201 CURVES" "$B --cohort-diff S-0129 S-0201 POSITIONS" "$B --orders S-0129 S-0201" "$B --orders C-0831 C-0930" "$B --hypotheses S-0129 S-0201" "$B --hypotheses S-0129 S-0201-STALE" "$B --hypotheses C-0831 C-0930" "$B --falsify S-0129 S-0201 H1" "$B --falsify S-0129 S-0201-STALE H1" "$B --claim S-0201-STALE S-0201 CURVES" "$B --workpaper S-0129 S-0201" "$B --conference C-0831 C-0930" "$B --causality" "$B --replay RUN-0201R"; do
    echo "### $ PYTHONPATH=src python3 -m irr_walk rootcause $args"; PYTHONPATH=src python3 -m irr_walk rootcause $args; e=$?; echo "exit=$e"; [ $e -eq 0 ] || exit 1; echo; done
  for args in "$B --claim S-0129 S-0201-STALE POSITIONS" "$B --swap S-0129 S-0201 FX" "$B --manifest S-9999"; do
    echo "### expected rejection: $ PYTHONPATH=src python3 -m irr_walk rootcause $args"; PYTHONPATH=src python3 -m irr_walk rootcause $args; e=$?; echo "exit=$e"; [ $e -eq 2 ] || exit 1; echo; done
  for p in inbound ladder manifest compare eliminate swap invalid h1 h2 h3 orders verdicts residual acceptance workpaper lab conference causality oracle smaller practicum key-answers; do
    echo "### $ PYTHONPATH=src python3 labs/ch18_rootcause.py $p"; PYTHONPATH=src python3 labs/ch18_rootcause.py $p || exit 1; echo; done
) > evidence/cli_run_ch18.txt 2>&1 || status=1
( B=data/ch19; LATE="--packs packs_late.csv --values values_late.csv --decisions decisions_late.csv"
  for args in "$B --validate --graph" "$B --heads" "$B --heads --at 2027-02-03T15:00:00" "$B --entitled ALCO PACK-2027-02-03" "$B --entitled SUPERVISORY-RETURN PACK-2027-02-03" "$B --entitled FINANCE-LEDGER PACK-2027-02-03" "$B --entitled INTERNAL-AUDIT PACK-2027-02-03" "$B --entitled MODEL-BACKTEST PACK-2027-02-03" "$B --both PACK-2027-02-03" "$B --propagate F-0202v1" "$B --ledger" "$B --notify" "$B --clock 2027-02-03" "$B $LATE --validate --propagate F-0202v1" "$B $LATE --ledger --notify" "$B --packs packs_parallel.csv --values values_parallel.csv --validate --suggest" "$B --packs packs_missing_edge.csv --suggest"; do
    echo "### $ PYTHONPATH=src python3 -m irr_walk restatement $args"; PYTHONPATH=src python3 -m irr_walk restatement $args; e=$?; echo "exit=$e"; [ $e -eq 0 ] || exit 1; echo; done
  for args in "$B --packs packs_missing_edge.csv --validate" "$B --entitled NOBODY PACK-2027-02-03" "$B --packs packs_missing_edge.csv --entitled SUPERVISORY-RETURN PACK-2027-02-03"; do
    echo "### expected rejection: $ PYTHONPATH=src python3 -m irr_walk restatement $args"; PYTHONPATH=src python3 -m irr_walk restatement $args; e=$?; echo "exit=$e"; [ $e -eq 2 ] || exit 1; echo; done
  for p in morning immutable graph heads validate consumers matrix opening propagate anchors effects telescope both ledger notify clock repair oracle research practicum key-answers; do
    echo "### $ PYTHONPATH=src python3 labs/ch19_restatement.py $p"; PYTHONPATH=src python3 labs/ch19_restatement.py $p || exit 1; echo; done
) > evidence/cli_run_ch19.txt 2>&1 || status=1
python3 tools/duplicate_prose_check.py manuscript > evidence/duplicate_prose.txt 2>&1 || status=1
python3 tools/wordcount.py manuscript --report evidence/wordcount_report.json > evidence/wordcount.txt 2>&1 || status=1
grep -q "agreement=PASS" evidence/wordcount.txt || status=1
python3 - <<'PY' > evidence/part1_budget.txt 2>&1 || status=1
import json, sys
r = json.load(open("evidence/wordcount_report.json"))
fs = [f for f in r["files"] if "/part1/" in f["path"]]
a, b = sum(f["method_a_words"] for f in fs), sum(f["method_b_words"] for f in fs)
print(f"PART 1 (Chapters 1-5 and examination; {len(fs)} files) method_a={a} method_b={b} target=100000 -> {'PASS' if min(a, b) >= 100000 else 'FAIL'}")
sys.exit(0 if min(a, b) >= 100000 else 1)
PY
python3 - <<'PY' > evidence/part2_budget.txt 2>&1 || status=1
import json, sys
r = json.load(open("evidence/wordcount_report.json"))
fs = [f for f in r["files"] if "/part2/" in f["path"]]
chs = [f for f in fs if "examination" not in f["path"]]
a, b = sum(f["method_a_words"] for f in fs), sum(f["method_b_words"] for f in fs)
for f in chs:
    ok = f["method_a_words"] >= 24000
    print(f"  {f['path']}: method_a={f['method_a_words']} method_b={f['method_b_words']} chapter budget 24000 -> {'MET' if ok else 'SHORT'}")
ok = min(a, b) >= 120000 and len(chs) == 5 and all(f["method_a_words"] >= 24000 for f in chs)
print(f"PART 2 (Chapters 6-10 and examination; {len(chs)} of 5 chapters) method_a={a} method_b={b} target=120000 -> {'PASS' if ok else 'FAIL'}")
print(f"CUMULATIVE method_a={r['total_method_a']} method_b={r['total_method_b']} of 750000 ({r['total_method_a'] / 7500:.2f}%)")
sys.exit(0 if ok else 1)
PY
python3 - <<'PY' > evidence/part3_budget.txt 2>&1 || status=1
import json, sys
r = json.load(open("evidence/wordcount_report.json"))
budgets = {"ch11": 29000, "ch12": 29000, "ch13": 29000, "ch14": 29000, "ch15": 29000}
fs = [f for f in r["files"] if "/part3/" in f["path"]]
chs = [f for f in fs if "examination" not in f["path"]]
a, b = sum(f["method_a_words"] for f in fs), sum(f["method_b_words"] for f in fs)
ok = True
for f in chs:
    key = f["path"].split("/")[-1][:4]
    need = budgets.get(key, 29000)
    met = f["method_a_words"] >= need
    ok &= met
    print(f"  {f['path']}: method_a={f['method_a_words']} method_b={f['method_b_words']} chapter budget {need} -> {'MET' if met else 'SHORT'}")
ok = ok and len(chs) == 5 and min(a, b) >= 145000
print(f"PART 3 (Chapters 11-15 and examination; {len(chs)} of 5 chapters) method_a={a} method_b={b} target=145000 -> {'PASS' if ok else 'FAIL'}")
print(f"CUMULATIVE method_a={r['total_method_a']} method_b={r['total_method_b']} of 750000 ({r['total_method_a'] / 7500:.2f}%)")
sys.exit(0 if ok else 1)
PY
python3 - <<'PY' > evidence/part4_budget.txt 2>&1 || status=1
import json, sys
r = json.load(open("evidence/wordcount_report.json"))
budgets = {"ch16": 29000, "ch17": 29000, "ch18": 29000, "ch19": 29000, "ch20": 29000}
fs = [f for f in r["files"] if "/part4/" in f["path"]]
chs = [f for f in fs if "examination" not in f["path"]]
a, b = sum(f["method_a_words"] for f in fs), sum(f["method_b_words"] for f in fs)
ok = True
for f in chs:
    key = f["path"].split("/")[-1][:4]
    need = budgets.get(key, 29000)
    met = f["method_a_words"] >= need
    ok &= met
    print(f"  {f['path']}: method_a={f['method_a_words']} method_b={f['method_b_words']} chapter budget {need} -> {'MET' if met else 'SHORT'}")
done = len(chs) == 5
ok = ok and (not done or min(a, b) >= 145000)
state = ("PASS" if ok else "FAIL") if done else ("IN PROGRESS" if ok else "FAIL")
print(f"PART 4 (Chapters 16-20 and examination; {len(chs)} of 5 chapters) method_a={a} method_b={b} target=145000 -> {state}")
print(f"CUMULATIVE method_a={r['total_method_a']} method_b={r['total_method_b']} of 750000 ({r['total_method_a'] / 7500:.2f}%)")
sys.exit(0 if ok else 1)
PY
tail -1 evidence/pytest.txt; tail -1 evidence/sql_check.txt; cat evidence/ch02_oracle_check.txt; cat evidence/ch03_oracle_check.txt; tail -1 evidence/ch04_oracle_check.txt; tail -1 evidence/ch05_oracle_check.txt; tail -1 evidence/ch06_oracle_check.txt; tail -1 evidence/ch07_oracle_check.txt; tail -1 evidence/ch08_oracle_check.txt; tail -1 evidence/ch09_oracle_check.txt; tail -1 evidence/ch10_oracle_check.txt; tail -1 evidence/ch11_oracle_check.txt; tail -1 evidence/ch12_oracle_check.txt; tail -1 evidence/ch13_oracle_check.txt; tail -1 evidence/ch14_oracle_check.txt; tail -1 evidence/ch15_oracle_check.txt; tail -1 evidence/part3_exam_oracle_check.txt; tail -1 evidence/ch16_oracle_check.txt; tail -1 evidence/ch17_oracle_check.txt; tail -1 evidence/ch18_oracle_check.txt; tail -1 evidence/ch19_oracle_check.txt; cat evidence/part1_budget.txt; cat evidence/part2_budget.txt; cat evidence/part3_budget.txt; cat evidence/part4_budget.txt; tail -1 evidence/duplicate_prose.txt; tail -3 evidence/wordcount.txt
echo "ALL CHECKS: $([ $status -eq 0 ] && echo PASS || echo FAIL)"
exit $status
