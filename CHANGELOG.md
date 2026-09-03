# Changelog

## 1.1.0

- Added drag-and-drop support for MKV files and folders.
- Removed the obsolete MKVToolNix `enable_av1` option.
- Prevented files with different track IDs or track order from entering the same batch.
- Fixed selection of a replacement default track when its ID is `0`.
- Added validation before a remuxed file replaces the original file.
- Added unique temporary and backup file names.
- Reported files that could not be scanned instead of skipping them silently.
- Limited GitHub release builds to Windows.
- Added regression tests for grouping and remux safety.
