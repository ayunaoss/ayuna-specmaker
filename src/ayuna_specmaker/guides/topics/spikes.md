# Spikes

A question that needs real work gets a small change of its own, which comes first. Its only
product is an answer.

1. **Start it:** `new spike-<what> --kind spike`. It adds its row to the roadmap, and the
   roadmap if there is none; correct the milestone with the user. The feature that waits names it
   under `Needs`, in its own row. Its design stays a draft until the spike is archived on main.
2. **Record,** one page, lite track: the question, the impact (confirmed, as always), the challenge,
   and the Experiment: what is tried, the limit in hours and money, the exact version, and
   each possible result with the features it changes, or `none`. Leave Answer empty.
   One fresh reviewer, readiness, reads it.
3. **Agree:** `phase <id> scrum` writes the one fixed story. On the user's yes:
   `phase <id> sprint --agreed "<their words>"`.
4. **Do it** in the `experiment/` folder of the change. No project file changes, and no
   real secrets or production data. Stop at the hours (the stop rule counts them) and at the
   money limit, which you have to watch yourself.
5. **Answer:** `Result: <one of the listed, or unclear>`, then the evidence and how to repeat it. When
   the result changes features, correct their rows now, and have the reviewer mark them
   (`check <id> --prepare-review`). After `unclear`, a waiting feature needs another
   spike, an assumption with a tripwire, or goes out of the roadmap.
6. `gates <id> 1`, the verifier with the instructions it writes, `ask <id> sprint 1`, one signature, `archive`.

**Found during a build:** stop the story and put a change request to the user. The built code stays
committed while the spike runs on a branch of its own; a lite change moves to the full track.
If only something built can answer the question, that part becomes an earlier feature.
