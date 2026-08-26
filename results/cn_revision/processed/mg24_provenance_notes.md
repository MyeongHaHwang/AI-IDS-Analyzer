# UNSW-MG24 provenance & label-granularity audit (revision S11)

- Captures: 7 train / 7 test, disjoint pcap files (capture-grouped split from `src/streaming/train.py`).
- Host overlap between roles: YES (76 overlapping IPv4 endpoints out of 114 train / 49909 test; first-100k-packet scans). Of these, 25 are private lab hosts (192.168.2.2, 192.168.3.255, 192.168.3.3, 192.168.3.4, 192.168.3.5, 192.168.3.6, 192.168.4.1, 192.168.4.100, 192.168.4.101, 192.168.4.191, 192.168.4.192, 192.168.4.200 ...); the rest are public internet background services (DNS/NTP/cloud endpoints).
- Attack-family overlap: both roles cover the same families (backdoor, benign, dos, password_attack, scanning, web_attack) -- by design each family has one train and one test capture.
- Time-range overlap (train x test capture pairs, scanned span): 2 overlapping pair(s) -- see JSON for pairs.
- Exact-duplicate windows across roles (2-decimal-rounded feature vectors, <=100k sampled rows/side): 79.88% of test windows also occur in some train capture.

## Per-test-capture duplicate share vs train

- `192.168.6.3.pcap`: 67.22% (sampled 100,000/514,496)
- `192.168.3.4.pcap`: 45.30% (sampled 100,000/239,216)
- `ddos1.pcap`: 99.99% (sampled 100,000/1,249,699)
- `scan2_nikto.pcap`: 79.48% (sampled 21,692/21,692)
- `backdoor2.pcap`: 97.22% (sampled 100,000/178,616)
- `ftp_password.pcap`: 89.01% (sampled 19,962/19,962)
- `shellshock.pcap`: 98.76% (sampled 42,613/42,613)

## Label granularity (HEURISTIC -- not ground truth)

Heuristic: the dominant attacker/victim IP pair is the most packet-heavy unordered IP pair within the first 100k packets of the capture; traffic touching neither IP of that pair is treated as benign background that inherits the capture-level attack label. This over-/under-counts multi-source attacks (e.g. DDoS) and any secondary attack flows, so the shares below are indicative only.

- `ddos1.pcap` (dos): the pair heuristic is UNRELIABLE here (top pair carries only 0.3% of packets -- multi-/spoofed-source attack). Victim-IP variant (top destination 192.168.4.249, 99,612 pkts): packets not involving the victim: 0.3%; distinct 5-tuples not involving the victim: 0.1% (of 49,838 tuples).
- `scan2_nikto.pcap` (scanning): attack pair ['192.168.4.192', '192.168.4.201'] (89.2% of packets); packets not involving the pair: 10.8%; distinct 5-tuples not involving the pair: 35.8% (of 352 tuples). Victim-IP variant (192.168.4.192): 10.8% pkts / 35.8% tuples.
- `backdoor2.pcap` (backdoor): attack pair ['192.168.4.200', '192.168.4.71'] (79.1% of packets); packets not involving the pair: 7.8%; distinct 5-tuples not involving the pair: 17.4% (of 883 tuples). Victim-IP variant (192.168.4.200): 9.0% pkts / 20.2% tuples.
- `ftp_password.pcap` (password_attack): attack pair ['192.168.4.200', '192.168.4.71'] (63.5% of packets); packets not involving the pair: 28.0%; distinct 5-tuples not involving the pair: 46.8% (of 250 tuples). Victim-IP variant (192.168.4.200): 29.6% pkts / 58.0% tuples.
- `shellshock.pcap` (web_attack): attack pair ['192.168.4.200', '192.168.4.71'] (72.1% of packets); packets not involving the pair: 20.3%; distinct 5-tuples not involving the pair: 20.6% (of 262 tuples). Victim-IP variant (192.168.4.200): 22.3% pkts / 31.3% tuples.

Interpretation caveat: capture-level labels assign every window in an attack pcap the attack class; the shares above bound how much co-captured background traffic may be mislabelled as attack under this convention.
