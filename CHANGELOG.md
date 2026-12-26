# Changelog

## 1.3.0

- Renamed the app to MKV Track Manager and simplified the dark theme.
- Added a Windows setup guide with screenshots. The app now checks standard MKVToolNix installation folders automatically.
- Removed an extra full-file copy when removing tracks. The original stays in place until the new file passes validation.
- Added per-file remux progress and checks for changes to the source file during processing.
- Sped up folder scans and skipped writes when the selected defaults already match.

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
