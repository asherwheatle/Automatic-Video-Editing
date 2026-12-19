# Phase 2 Results

Date: 2026-12-19. Same computer as Phase 0.

## New functions

- **Job runner** (`jobs.py`): one job at a time, with progress, remaining time and cancellation. Phase 3 will use it.
- **Saved stages** (`pipeline.py`): after a stop, the analysis continues from the last completed stage. A changed recording or a different model starts the necessary stages again.
- **Safe files:** the application replaces each project file in one step. A cancelled export leaves no files.
- **Title and trim points:** a new analysis keeps the title, and the trim points that the user confirmed.
- **Quotation limit:** a warning above 500 verses or 25% of the spoken words. It does not apply to Bible text in the public domain.
- **Disk space:** an error before the work starts, not during it.

## Test with three new sermons

We made a list of the readings from each full transcript. Then we compared it with the results.
"Before" is the fair test: the rules had not seen these sermons.

| Sermon | Readings found, before | Incorrect captions, before | Readings found, after | Incorrect captions, after |
|---|---|---|---|---|
| Don't Let Your Fire Go Out | 8 of 11 | 3 of 14 | 8 of 11 | 0 of 12 |
| How Bad Do You Want It? | 8 of 8 | 0 of 15 | 8 of 8 | 0 of 15 |
| Perseverance of the Saints | 7 of 9 | 1 of 13 | 7 of 9 | 0 of 12 |
| **Total** | **23 of 28 (82%)** | **4 of 42 (10%)** | **23 of 28 (82%)** | **0 of 39** |

- **The target of 90% is not met on new sermons.** The target for incorrect captions (10% or less) is met.
- A reading counts only if the captions show all of its verses.
- The two Phase 0 sermons did not change: 30 of 30 readings, 0 incorrect captions.
- The same pastor speaks in the three sermons. Sermons from other pastors are still necessary.
- The list comes from the transcripts, not from a person who listened.

### Changes to the rules

1. A short verse without a spoken reference is now a suggestion and not a caption. An example is "love your neighbor as yourself".
2. Unclear verses in the middle of a reading do not hide the full reading. The application now shows 1 Thessalonians 5:15-18.

### Missed readings

| Reading | Cause |
|---|---|
| 1 Corinthians 13:7 | The NIV and the BSB use different words. The pastor also said verse 8. |
| 1 Thessalonians 5:19 | Same. The captions show verses 15 to 18. |
| James 1:22 | The transcript has errors. The caption shows verse 23. |
| Revelation 14:12 (second time) | The NIV and the BSB use different words. It is a suggestion. |
| Hebrews 11:1 | The transcript did not contain the word "Hebrews". It is a suggestion. |

At least three of the five causes are the Bible version. **An NIV file is now the most important improvement.** This is an expectation. It is not tested.
