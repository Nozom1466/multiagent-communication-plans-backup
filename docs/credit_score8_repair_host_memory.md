# Host-memory scheduling adjustment

The two initial formal allocations were requeued at about 12:00 EST on
December 3. Six accepted formal episodes were preserved. Inspection showed
idle A100 40GB GPUs that could not fit the original 48 GiB host-memory request.
Engineering accounting reported a highest batch MaxRSS of 11,455,792 KiB
(about 10.93 GiB); host memory was therefore reserved at 20 GiB for subsequent
allocations. Both the node-memory request and the inherited per-GPU host-memory
default were updated. This is CPU host RAM, not GPU memory or model context.

All runs retain the same A100 40GB GPU class, eight allocated CPUs, model
weights, precision, inference configuration, services and episode budgets.
The first six accepted episodes remain in the comparison and are explicitly
identified as predating this adjustment. Interrupted attempts are retained;
only unfinished episodes resume in fresh attempts. No accepted outcome is
replaced. Hardware contention, host-memory limits and service restarts remain
relevant to wall-clock measurements and are recorded rather than assumed equal.

The original frozen allocation policy is preserved. Separate operational
receipts record this adjustment and the shorter 30-minute backfill window;
they are hashed during final delivery. Scheduler accounting includes actual
host-memory and CPU allocations. All 180 formal cases and the experimental
runtime remain unchanged.
