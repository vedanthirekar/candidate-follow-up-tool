# How I checked it

## Automated tests

```
> python -m pytest -q
167 passed in 28.32s
```

They run the same code the page runs. The test files are in `tests/fixtures/`.

| What was tested | Result |
|---|---|
| The sample export | 32 overdue: Dana Wu 16, Mike Torres 7, Unassigned 9 |
| Empty file, and a file with only the header row | Clear message, no crash |
| A required column missing | Clear message naming the column |
| Columns in a different order, plus an extra column | Same result as the sample |
| Messy rows (`messy.csv`): no date, impossible date, future date, no status, no name, short row | Held back on the Data Review sheet with a reason |
| No hiring manager | Rules still apply; overdue ones go to the Unassigned file |
| `=1+1` in a cell, non-English names | Kept as plain text, never run as a formula |
| Dates in different formats: `17-11-2026`, `2026-11-20`, `Nov 21, 2026`, `20-Nov-26`, `10/11/2026` | Read correctly. Day or month first is learned from the file; if the file contradicts itself, the row is held back |
| Exact duplicates, the same person applying to two jobs, and two rows that disagree | Merged; kept separate with an "Also applied" note; held back for review |
| 20,000 rows | Finishes, and every row is accounted for |
| Every run | Overdue + on track + closed + held back + merged = rows read, or the run stops |

