# Redis Cluster Failover — Verified Topic Notes

- Keyspace: `16,384` hash slots (`CRC16(key) mod 16384`)
- **Node 1:** Slots `0-5460` (Primary, paired with **Replica 1**)
- **Node 2:** Slots `5461-10922` (Primary)
- **Node 3:** Slots `10923-16383` (Primary)
- Failure flow:
  1. `0s – 3.5s`: Healthy gossip mesh & replication stream from `Node 1` to `Replica 1`.
  2. `3.5s – 6.2s`: `Node 1` times out; `Node 2` and `Node 3` confirm majority quorum (`2/3`).
  3. `6.2s – 10s`: `Replica 1` is promoted to Primary for slots `0-5460` with write guardrails active.
