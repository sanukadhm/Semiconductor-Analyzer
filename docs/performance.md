# Performance and validation environment

The 10.2 performance check was performed on the development machine.

| Check | Result |
| --- | --- |
| Platform | Windows 11 |
| Python | 3.13.7 |
| UI mode | Offscreen Qt capture |
| 25,000-record CSV write | 0.054 s |
| 25,000-record experimental import/inspection | 0.283 s |
| 1N4004 171-record PDF report export | 0.520 s |
| 1N4004 PDF size | 53,941 bytes |

The 25,000-record test confirms bounded UI preview behavior: the complete
dataset remains in memory for inspection, while only 500 rows are rendered in
the Qt table. This measured 25k import remains below the UI freeze threshold
for a normal synchronous operation on the test environment. A future
streaming or background-worker implementation is optional if file sizes or
hardware materially change.

PDF export is synchronous in the current MVP and is suitable for a one- or
small-multi-page report. Large datasets should use CSV exports or future
background export support rather than embedding every record in a PDF.
