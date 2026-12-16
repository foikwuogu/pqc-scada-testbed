# Superseded DNP3 rows

`dnp3_slow_links_before_master_fix.jsonl` holds the DNP3 connections on radio900_25k, radio_12k5 and
satellite_geo from the first full run, with the outstation's default confirm timeouts (`variant: default`)
and with them raised to 60 s (`variant: dnp3_tuned`). In those runs the DNP3 master kept OpenDNP3's default
10 s task start timeout, so on the 19.2 kbps radio some integrity polls failed with FAILURE_START_TIMEOUT
although the TLS session was up (77 of 3,330 default connections, 85 of 3,330 tuned). Raising the outstation
confirm timeouts did not change this. The master was fixed (taskStartTimeout = request timeout) and these
links were measured again; the new rows are in `../raw.jsonl` (3,330 of 3,330 succeeded). The old rows are
kept for transparency and are not used in any summary or figure.
