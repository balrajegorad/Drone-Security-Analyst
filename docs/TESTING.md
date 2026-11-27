# Testing and validation

## Evidence and results
| Test | Expected | Observed | Status |
|---|---|---|---|
| Scripted property day | 20 frames, 20 observations, 6 entities, 7 alerts | Session 10 screenshots and CSVs match | Historical pass |
| Truck log | Garage at 12:00 | Exact event log entry, frame 136 | Pass |
| Loitering | Main Gate at 00:01 | High alert in screenshot | Pass |
| Truck repeat visit | Two entries | Session 10 entity and alert | Pass |
| Object/time event query | Linked frame IDs | API implementation inspected; live query not rerun | Pending integration |
| Summary and follow-up | Context-aware answers | Earlier chat examples successful; one person-count error prompted guard changes | Historical partial pass |
| Uploaded MP4 | Indexed observations | Session 11: 56/56; Session 12: 24/24 | Pass for storage |
| Uploaded MP4 security alerts | Evidence-based alerts | Zero in both runs | Not validated |
| YOLO selective inference | Fewer VLM calls | 56 uncertain-detection fallbacks in Session 11 | Failed optimization |
| Stable unit suite | All pass | 16/16 executed during documentation preparation | Pass |

## Automated tests
Run `python -m unittest discover -s tests -p "test_*.py" -v`. See `unit_test_output.txt`. Tests cover capture context, factual guard, detector normalization, selective inference, spatial boxes, simulation rules, negative and duplicate review cases, job success and failure. These are not full database/model integration tests.

## Emergency scenarios
Session 10: medium night activity at 00:00; high loitering at 00:01; critical warehouse intrusion at 02:10; high altitude violation at 09:30 (128 m); medium repeat visit at 12:00; medium low battery at 15:40 (19%); medium night van at 23:10. Verify fresh simulation after installing stable code.

## Experiments
| Run | Frames | Entities | Alerts | Notes |
|---|---:|---:|---:|---|
| 9 | 56 | 3 | 0 | Earlier full VLM run; user reported 67 min |
| 11 | 56 | 2 | 0 | 56 uncertain-detection fallbacks; 42 daylight, 12 dark, 2 uncertain |
| 12 | 24 | 1 | 0 | Five-second sampling; 24 full-VLM analyses; 17 daylight, 7 dark |

The workload fell by 57.1% from 56 to 24 frames, not a demonstrated speedup. Session start/end timestamps describe the sampled video timeline, not processing duration. No precision/recall ground truth or wall-clock timing for Sessions 11–12 is available. The synthetic video is not representative of all real aerial footage.

## Final manual checks
- Fresh simulation and exact truck log / loitering alert.
- Object search and time-window event search using Swagger.
- Chat summary, truck count, follow-up and night alerts in the same session.
- Short MP4 upload and job progress; inspect actual outputs without forcing alerts.
- Record measured processing duration, hardware and model if time permits.
