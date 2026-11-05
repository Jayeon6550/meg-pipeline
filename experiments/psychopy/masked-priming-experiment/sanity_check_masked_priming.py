"""Check a KIT recording against the events.tsv written by the experiment.

Run after every acquisition::

    python sanity_check_masked_priming.py --con <recording.con> --events <..._events.tsv>

What is checked
---------------
1. Pulse counts per trigger channel (MISC 001..008 = KIT 224..231) in the
   .con file against the pulses the experiment reports it sent (prime 224,
   target 225, response 226 by default).
2. The sequence of pulses: the recording must show the same ordered list of
   channels (prime, target, response, prime, ...) as events.tsv.
3. Prime-to-target intervals: the recorded interval between the prime pulse
   and the target pulse of each trial against the one logged by the
   experiment (the prime duration, e.g. 4 frames = 33.3 ms).
4. Reaction times: for every response pulse, the recorded delay from the
   preceding target pulse is compared with ``response_time`` in events.tsv.
   The pulse follows the press on the next flip, so the recorded delay is
   expected to exceed the reaction time by 0 to ~2 frames.

A log of the output is written next to the .con file.
"""

import argparse
import csv
import os
import sys

import numpy as np

CHANNELS = {224: "MISC 001", 225: "MISC 002", 226: "MISC 003", 227: "MISC 004",
            228: "MISC 005", 229: "MISC 006", 230: "MISC 007", 231: "MISC 008"}
THRESHOLD = 0.2          # analog pulse threshold on the MISC channels
SAME_FRAME_S = 0.003     # pulses closer than this are one event (same frame)


class Tee:
    def __init__(self, *files):
        self.files = files

    def write(self, obj):
        for f in self.files:
            f.write(obj)
            f.flush()

    def flush(self):
        for f in self.files:
            f.flush()


def read_events(path):
    with open(path, newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh, delimiter="\t")]
    sent = [r for r in rows if r.get("sent", "1") == "1"]
    for r in sent:
        r["lines"] = tuple(sorted(int(x) for x in r["channel"].split(",")))
    return sent


def rising_edges(signal, threshold):
    above = signal > threshold
    return np.where(np.diff(above.astype(int)) == 1)[0] + 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--con", required=True, help="KIT .con recording")
    ap.add_argument("--events", required=True, help="*_events.tsv written by the experiment")
    ap.add_argument("--threshold", type=float, default=THRESHOLD)
    ap.add_argument("--frame-ms", type=float, default=8.333, help="display frame duration")
    args = ap.parse_args()

    import mne
    logfile = open(args.con + "_sanity_check_log.txt", "w", encoding="utf-8")
    sys.stdout = Tee(sys.__stdout__, logfile)

    events = read_events(args.events)
    print("events.tsv: %d pulses sent (%s)" % (len(events), os.path.basename(args.events)))
    expected_counts = {}
    for r in events:
        for ln in r["lines"]:
            expected_counts[ln] = expected_counts.get(ln, 0) + 1

    raw = mne.io.read_raw_kit(args.con, preload=True, verbose="error")
    sfreq = raw.info["sfreq"]
    print("recording: %s, %.0f Hz, %.1f s" % (os.path.basename(args.con), sfreq, raw.times[-1]))

    detected = []          # (time, line)
    actual_counts = {}
    for line, name in CHANNELS.items():
        if name not in raw.ch_names:
            print("  %s (%d): channel not in recording" % (name, line))
            continue
        sig = raw.get_data(picks=name)[0]
        idx = rising_edges(sig, args.threshold)
        actual_counts[line] = len(idx)
        detected.extend((i / sfreq, line) for i in idx)
    detected.sort()

    print("\n1) PULSE COUNTS PER CHANNEL")
    ok_counts = True
    for line in sorted(CHANNELS):
        exp, act = expected_counts.get(line, 0), actual_counts.get(line, 0)
        flag = "" if exp == act else "   <-- MISMATCH"
        if exp != act:
            ok_counts = False
        print("  %d (%s): expected %4d, recorded %4d%s" % (line, CHANNELS[line], exp, act, flag))
    print("  total: expected %d, recorded %d" % (sum(expected_counts.values()), sum(actual_counts.values())))

    # group pulses on the same sample into events (none expected with single lines)
    grouped = []
    for t, line in detected:
        if grouped and t - grouped[-1][0] <= SAME_FRAME_S:
            grouped[-1][1].add(line)
        else:
            grouped.append([t, {line}])
    rec_seq = [(t, tuple(sorted(lines))) for t, lines in grouped]

    print("\n2) PULSE SEQUENCE")
    ok_seq = len(rec_seq) == len(events)
    print("  events expected %d, recorded %d" % (len(events), len(rec_seq)))
    n = min(len(rec_seq), len(events))
    first_bad = None
    for i in range(n):
        if rec_seq[i][1] != events[i]["lines"]:
            first_bad = i
            ok_seq = False
            break
    if first_bad is not None:
        print("  first mismatch at event %d: expected %s (%s), recorded %s at %.3f s"
              % (first_bad, events[first_bad]["lines"], events[first_bad]["trial_type"],
                 rec_seq[first_bad][1], rec_seq[first_bad][0]))
    else:
        print("  the first %d events match in order" % n)

    print("\n3) PRIME-TO-TARGET INTERVALS (recorded minus logged)")
    ok_int = True
    if ok_seq:
        devs = []
        for i in range(1, len(events)):
            if events[i]["trial_type"] == "target" and events[i - 1]["trial_type"] == "prime" \
                    and events[i]["trial_index"] == events[i - 1]["trial_index"]:
                logged = float(events[i]["stim_time"]) - float(events[i - 1]["stim_time"])
                devs.append((rec_seq[i][0] - rec_seq[i - 1][0]) - logged)
        if devs:
            devs = np.array(devs) * 1000
            print("  %d trials: mean %.2f ms, min %.2f, max %.2f" % (len(devs), devs.mean(), devs.min(), devs.max()))
            if abs(devs).max() > args.frame_ms:
                ok_int = False
                print("  <-- an interval differs from the log by more than one frame")
        else:
            print("  no prime/target pairs in events.tsv")
    else:
        print("  skipped (sequence mismatch)")

    print("\n4) REACTION TIMES (response pulse - target pulse)")
    ok_rt = True
    if ok_seq:
        devs = []
        last_target = None
        for i, ev in enumerate(events):
            if ev["trial_type"] == "target":
                last_target = rec_seq[i][0]
            elif ev["trial_type"].startswith("response_") and last_target is not None:
                rt = float(ev["response_time"]) if ev["response_time"] not in ("n/a", "") else None
                if rt is not None:
                    devs.append((rec_seq[i][0] - last_target) - rt)
        if devs:
            devs = np.array(devs) * 1000
            print("  %d responses: recorded delay minus logged RT: mean %.2f ms, min %.2f, max %.2f"
                  % (len(devs), devs.mean(), devs.min(), devs.max()))
            if devs.min() < -1.0 or devs.max() > 2.5 * args.frame_ms:
                ok_rt = False
                print("  <-- outside the expected 0 .. ~2 frames window")
        else:
            print("  no responses with a logged RT")
    else:
        print("  skipped (sequence mismatch)")

    all_ok = ok_counts and ok_seq and ok_int and ok_rt
    print("\nRESULT: %s" % ("ALL CHECKS PASSED" if all_ok else "CHECK FAILED"))
    print("  counts %s, sequence %s, prime-target intervals %s, reaction times %s"
          % tuple("ok" if x else "FAIL" for x in (ok_counts, ok_seq, ok_int, ok_rt)))
    sys.stdout = sys.__stdout__
    logfile.close()
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
