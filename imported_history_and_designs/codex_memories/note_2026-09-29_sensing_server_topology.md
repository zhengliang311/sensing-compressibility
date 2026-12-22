# Update: sensing-compressibility server topology

Remember only non-secret connection topology for the canonical D-drive sensing-compressibility project:

- The traffic-building SSH gateway has GPU1 on port 22916, GPU2 on port 23035, CPU1 on port 22945, and CPU2 on port 23565, all at `tf290q6n.zjz-service.cn`.
- `311linux` (alias `server3112080`, currently the Linux side of a dual-boot machine) is a separate server at the same gateway domain on port 24856.
- The HPC login is `202.197.46.16:22` and must be reached through GPU2, not directly. Its `node001`–`node006` are CPU nodes with 192 cores each; `node007` has four 12 GB GPUs.
- On 2026-09-29, bounded authentication and read-only identity checks succeeded for 311linux and for GPU2 to the HPC login. This is point-in-time connectivity, not evidence that future logins or compute nodes will remain available.

Do not record passwords, password-equivalent usernames, or secrets in memory or the repository. Obtain current credentials only through a secure transient mechanism, keep them in temporary environment variables during use, and avoid printing them.
