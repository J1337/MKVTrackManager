# Changelog

## 1.2.0

- Added **Remove all** and **Restore all** to each audio and subtitle list. Each list shows how many tracks you’re keeping.
- Added a green **+** to restore individual tracks. The first track you restore to an empty list becomes the default.
- Fixed a Windows encoding issue that prevented some MKV files with non-ASCII metadata from loading.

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
