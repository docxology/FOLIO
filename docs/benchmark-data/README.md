# FOLIO benchmark receipts

The tracked JSON files preserve the benchmark summaries used by the manuscript
figure recipes and the timing samples used to verify those summaries.
The [benchmark methods](../evaluation.md#current-benchmark-methods) define the
workloads and the [reproduction chapter](../reproducibility.md#run-the-current-benchmarks)
gives the commands for a new run.

- [Workspace summary](folio.json) and [timing samples](folio-samples.json)
  cover workspace operations at the recorded corpus sizes.
- [P3IF replay](p3if-replay.json) records replay measurements from the
  retained comparison cases.
- [Navigation summary](p3if-navigation.json) and [samples](p3if-navigation-samples.json)
  compare the two reader paths. The [scale summary](p3if-navigation-scale.json)
  and [scale samples](p3if-navigation-scale-samples.json) record the
  corresponding larger-declaration workloads.

Compare timings within the recorded workload, environment, and cache condition.
Keep new measurements in a separate output directory.
