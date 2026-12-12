# Report review · round two

* A1-01. The first HTML report conflated a linear vector scan with the cost of service ranking. The cost section now distinguishes a fixed number of maximum searches in the research scorer from full sorting in the service. In the worst case sorting costs O(n log n).
* The report includes the existing three-pass throughput measurement from results/throughput.json. It isolates the research scorer from storage, clients and network latency. It does not estimate deployed throughput.
* The example comparison explicitly identifies public training data and the setup section distinguishes local inference from runtime telemetry.

All protocols, settings, scorer implementations, predictive results, timing data and QA files are unchanged. The development freeze and independent QA manifests still apply.
