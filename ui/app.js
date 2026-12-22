// MKV Track Changer - Frontend JavaScript

// Application state
const state = {
  groups: [],
  selections: {}, // { groupId: { audioTrackId: number|null, subtitleTrackId: number|null } }
  trackKeep: {}, // { groupId: { audio: Set of track IDs to keep, subtitle: Set of track IDs to keep } }
  isProcessing: false,
  mkvToolNixInstalled: false,
};

let initialized = false;

// Wait for pywebview API to be ready
window.addEventListener("pywebviewready", () => {
  console.log("pywebview ready");
  initialize();
});

// Also try to initialize on DOMContentLoaded in case pywebviewready already fired
document.addEventListener("DOMContentLoaded", () => {
  // Small delay to ensure pywebview is ready
  setTimeout(() => {
    if (window.pywebview && window.pywebview.api) {
      initialize();
    }
  }, 100);
});

// Progress callbacks (called from Python)
window.onScanProgress = function (current, total, filename) {
  updateProgress(current, total, `Scanning: ${filename}`);
};

window.onApplyProgress = function (current, total, filename) {
  updateProgress(current, total, `Processing ${current}/${total}: ${filename}`);
};

// Called by the Python drop handler with full native paths.
window.onNativeDrop = async function (paths) {
  if (state.isProcessing || !Array.isArray(paths) || paths.length === 0) return;
  await scanFiles([...new Set(paths)]);
};

// Initialize the application
async function initialize() {
  if (!window.pywebview || !window.pywebview.api) {
    console.log("Waiting for pywebview API...");
    return;
  }

  if (initialized) return;
  initialized = true;

  // Set up event listeners
  document
    .getElementById("select-file-btn")
    .addEventListener("click", handleSelectFile);
  document
    .getElementById("select-folder-btn")
    .addEventListener("click", handleSelectFolder);
  document
    .getElementById("apply-btn")
    .addEventListener("click", handleApplyChanges);
  setUpDropZone();

  // Check MKVToolNix installation
  await checkMkvToolNix();
}

// Set up native file and folder drag-and-drop.
function setUpDropZone() {
  const dropZone = document.getElementById("drop-zone");
  let dragDepth = 0;

  for (const eventName of ["dragenter", "dragover", "dragleave", "drop"]) {
    window.addEventListener(eventName, (event) => {
      event.preventDefault();
      event.stopPropagation();
    });
  }

  dropZone.addEventListener("dragenter", () => {
    dragDepth++;
    dropZone.classList.add("drag-over");
  });

  dropZone.addEventListener("dragover", (event) => {
    event.dataTransfer.dropEffect = "copy";
  });

  dropZone.addEventListener("dragleave", () => {
    dragDepth--;
    if (dragDepth <= 0) {
      dragDepth = 0;
      dropZone.classList.remove("drag-over");
    }
  });

  dropZone.addEventListener("drop", () => {
    dragDepth = 0;
    dropZone.classList.remove("drag-over");
  });
}

// Check if MKVToolNix is installed
async function checkMkvToolNix() {
  try {
    const result = await pywebview.api.check_mkvtoolnix();
    state.mkvToolNixInstalled = result.installed;

    if (!result.installed) {
      showError(
        result.error ||
          "MKVToolNix is not installed. Please install it from https://mkvtoolnix.download",
      );
      disableButtons(true);
    } else {
      console.log("MKVToolNix found:", result.version);
    }
  } catch (error) {
    console.error("Error checking MKVToolNix:", error);
    showError("Failed to check MKVToolNix installation.");
  }
}

// Handle file selection
async function handleSelectFile() {
  if (state.isProcessing) return;

  try {
    const result = await pywebview.api.select_file();
    if (result && result.path) {
      await scanFiles([result.path]);
    }
  } catch (error) {
    console.error("Error selecting file:", error);
    showError("Failed to select file: " + error);
  }
}

// Handle folder selection
async function handleSelectFolder() {
  if (state.isProcessing) return;

  try {
    const result = await pywebview.api.select_folder();
    if (result && result.path) {
      await scanFiles([result.path]);
    }
  } catch (error) {
    console.error("Error selecting folder:", error);
    showError("Failed to select folder: " + error);
  }
}

// Scan files and group by track layout
async function scanFiles(paths, preserveMessages = false) {
  state.isProcessing = true;
  if (!preserveMessages) {
    hideError();
    hideSuccessMessage();
  }
  showProgress(true, "Scanning files...");
  hidePlaceholder();

  try {
    const result = await pywebview.api.scan_files(paths);

    if (result.error) {
      showError(result.error);
      showPlaceholder();
      showProgress(false);
      state.isProcessing = false;
      return;
    }

    state.groups = result.groups || [];
    state.selections = {};

    // Initialize selections with current defaults
    for (const group of state.groups) {
      state.selections[group.id] = {
        audioTrackId: group.currentDefaultAudio,
        subtitleTrackId: group.currentDefaultSubtitle,
      };

      // Initialize all tracks as "keep" by default
      state.trackKeep[group.id] = {
        audio: new Set(group.audioTracks.map((t) => t.id)),
        subtitle: new Set(group.subtitleTracks.map((t) => t.id)),
      };
    }

    renderGroups();
    showProgress(false);

    if (state.groups.length === 0) {
      showError("No MKV files found in the selected location.");
      showPlaceholder();
    } else {
      document.getElementById("apply-section").style.display = "flex";
      if (!preserveMessages && result.skippedFiles?.length) {
        showErrorWithList(
          `${state.groups.reduce((count, group) => count + group.files.length, 0)} files loaded.`,
          result.skippedFiles.map((file) => ({
            filename: file.filename,
            reason: file.error,
          })),
        );
      }
    }
  } catch (error) {
    console.error("Error scanning files:", error);
    showError("Failed to scan files: " + error);
    showPlaceholder();
    showProgress(false);
  }

  state.isProcessing = false;
  updateApplyButton();
}

// Render all groups
function renderGroups() {
  const container = document.getElementById("groups-container");

  if (state.groups.length === 0) {
    container.innerHTML = "";
    return;
  }

  container.innerHTML = state.groups
    .map((group, index) => renderGroup(group, index))
    .join("");

  container.querySelectorAll(".track-section").forEach((section) => {
    section.addEventListener("change", handleTrackSelection);
    section.addEventListener("click", handleTrackRemoveClick);
  });

  // Add event listeners for toggle buttons
  container.querySelectorAll(".toggle-files-btn").forEach((btn) => {
    btn.addEventListener("click", handleToggleFiles);
  });
}

// Render a single group
function renderGroup(group, index) {
  const fileCount = group.files.length;
  const fileLabel = fileCount === 1 ? "1 file" : `${fileCount} files`;

  // Preview of files
  const previewFiles = group.files.slice(0, 3);
  const previewText = previewFiles
    .map((f) => escapeHtml(f.filename))
    .join(", ");
  const moreText = fileCount > 3 ? ` (+${fileCount - 3} more)` : "";

  return `
        <div class="group-card fade-in" data-group-id="${escapeHtml(group.id)}">
            <div class="group-header" data-group-id="${escapeHtml(group.id)}">
                <div class="group-title">
                    <h3>Group ${index + 1}</h3>
                    <span class="file-count">${fileLabel}</span>
                </div>
                <button class="toggle-files-btn btn btn-secondary" data-group-id="${escapeHtml(group.id)}" style="padding: 6px 12px; font-size: 0.8rem;">
                    Hide Files
                </button>
            </div>

            <div class="file-list" id="file-list-${index}">
                <div class="file-list-header">
                    <svg class="btn-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width: 14px; height: 14px;">
                        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
                    </svg>
                    Files in this group
                </div>
                <div class="file-list-items">
                    ${group.files.map((f) => `<div class="file-item">${escapeHtml(f.relativePath || f.filename)}</div>`).join("")}
                </div>
            </div>

            <div class="group-content">
                <div class="track-section" data-type="audio">
                    <div class="track-section-header">
                        <svg class="track-section-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"></polygon>
                            <path d="M15.54 8.46a5 5 0 0 1 0 7.07"></path>
                            <path d="M19.07 4.93a10 10 0 0 1 0 14.14"></path>
                        </svg>
                        Audio Tracks
                        <div class="track-actions">${renderTrackActions(group, "audio")}</div>
                    </div>
                    <div class="track-options">
                        ${renderTrackOptions(group, "audio", index)}
                    </div>
                </div>

                <div class="track-section" data-type="subtitle">
                    <div class="track-section-header">
                        <svg class="track-section-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path>
                        </svg>
                        Subtitle Tracks
                        <div class="track-actions">${renderTrackActions(group, "subtitle")}</div>
                    </div>
                    <div class="track-options">
                        ${renderTrackOptions(group, "subtitle", index)}
                    </div>
                </div>
            </div>
        </div>
    `;
}

function renderTrackActions(group, type) {
  const total = group[`${type}Tracks`].length;
  if (!total) return "";
  const kept = state.trackKeep[group.id][type].size;
  return `
    <span>${kept} of ${total} kept</span>
    <button type="button" class="btn btn-secondary" data-action="remove"
            aria-label="Remove all ${type} tracks" ${kept === 0 ? "disabled" : ""}>Remove all</button>
    <button type="button" class="btn btn-secondary" data-action="restore"
            aria-label="Restore all ${type} tracks" ${kept === total ? "disabled" : ""}>Restore all</button>
  `;
}

// Render track options for a group
function renderTrackOptions(group, trackType, groupIndex) {
  const tracks =
    trackType === "audio" ? group.audioTracks : group.subtitleTracks;
  const inputName = `group-${groupIndex}-${trackType}`;

  if (!tracks || tracks.length === 0) {
    return '<div class="no-tracks">No tracks found</div>';
  }

  const currentSelection = state.selections[group.id];
  const selectedId =
    trackType === "audio"
      ? currentSelection?.audioTrackId
      : currentSelection?.subtitleTrackId;

  const keepSet = state.trackKeep[group.id]?.[trackType] || new Set();

  return tracks
    .map((track) => {
      const isSelected = track.id === selectedId;
      const isKept = keepSet.has(track.id);

      // Build display label
      let label = "";
      if (track.language) {
        label += track.language.toUpperCase();
      }
      if (track.name) {
        label += label ? ` - ${track.name}` : track.name;
      }
      if (!label) {
        label = `Track ${track.id}`;
      }

      // Build details
      let details = [];
      if (track.codec) details.push(track.codec);
      if (track.channels) details.push(track.channels);
      if (track.isForced) details.push("Forced");
      const detailsStr = details.join(" • ");

      return `
            <div class="track-row ${!isKept ? "track-removed" : ""}">
                <label class="track-option ${isSelected ? "selected" : ""} ${!isKept ? "disabled" : ""}" for="${inputName}-${track.id}">
                    <input type="radio"
                           id="${inputName}-${track.id}"
                           name="${inputName}"
                           value="${track.id}"
                           data-group-id="${escapeHtml(group.id)}"
                           data-track-type="${trackType}"
                           ${isSelected ? "checked" : ""}
                           ${!isKept ? "disabled" : ""}>
                    <span class="radio-custom"></span>
                    <span class="track-info">
                        <span class="track-name">${escapeHtml(label)}</span>
                        ${detailsStr ? `<span class="track-details">${escapeHtml(detailsStr)}</span>` : ""}
                    </span>
                    <button type="button"
                            class="track-remove-btn ${!isKept ? "track-restore-btn" : ""}"
                            data-group-id="${escapeHtml(group.id)}"
                            data-track-type="${trackType}"
                            data-track-id="${track.id}"
                            title="${isKept ? "Remove this track" : "Restore this track"}">
                        ${isKept ? '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 6L6 18M6 6l12 12"/></svg>' : '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 5v14M5 12h14"/></svg>'}
                    </button>
                </label>
            </div>
        `;
    })
    .join("");
}

// Handle track selection (default)
function handleTrackSelection(event) {
  const radio = event.target;
  const groupId = radio.dataset.groupId;
  const trackType = radio.dataset.trackType;
  const trackId = parseInt(radio.value, 10);

  if (!state.selections[groupId]) {
    state.selections[groupId] = { audioTrackId: null, subtitleTrackId: null };
  }

  if (trackType === "audio") {
    state.selections[groupId].audioTrackId = trackId;
  } else {
    state.selections[groupId].subtitleTrackId = trackId;
  }

  // Update visual selection state
  const groupCard = radio.closest(".group-card");
  const section = radio.closest(".track-section");
  section.querySelectorAll(".track-option").forEach((opt) => {
    opt.classList.remove("selected");
  });
  radio.closest(".track-option").classList.add("selected");

  updateApplyButton();
}

// Handle track remove/restore button click
function handleTrackRemoveClick(event) {
  const btn = event.target.closest("button");
  if (!btn || state.isProcessing) return;
  event.preventDefault();

  const section = event.currentTarget;
  const type = section.dataset.type;
  const groupId = section.closest(".group-card").dataset.groupId;
  const index = state.groups.findIndex((group) => group.id === groupId);
  const group = state.groups[index];
  const tracks = group[`${type}Tracks`];
  const kept = state.trackKeep[groupId][type];
  const selection = state.selections[groupId];
  const key = `${type}TrackId`;

  if (btn.dataset.action === "remove") {
    kept.clear();
    selection[key] = null;
  } else if (btn.dataset.action === "restore") {
    tracks.forEach((track) => kept.add(track.id));
    selection[key] ??= type === "audio"
      ? group.currentDefaultAudio
      : group.currentDefaultSubtitle;
  } else {
    const id = Number(btn.dataset.trackId);
    if (kept.has(id)) {
      kept.delete(id);
      if (selection[key] === id) {
        selection[key] = tracks.find((track) => kept.has(track.id))?.id ?? null;
      }
    } else {
      if (!kept.size) selection[key] = id;
      kept.add(id);
    }
  }

  section.querySelector(".track-actions").innerHTML = renderTrackActions(group, type);
  section.querySelector(".track-options").innerHTML = renderTrackOptions(group, type, index);
  updateApplyButton();
}

// Handle toggle files list
function handleToggleFiles(event) {
  const btn = event.target.closest(".toggle-files-btn");
  const groupId = btn.dataset.groupId;
  const groupCard = btn.closest(".group-card");
  const fileList = groupCard.querySelector(".file-list");

  if (fileList.style.display === "none") {
    fileList.style.display = "block";
    btn.textContent = "Hide Files";
  } else {
    fileList.style.display = "none";
    btn.textContent = "Show Files";
  }
}

// Update apply button state
function updateApplyButton() {
  const applyBtn = document.getElementById("apply-btn");
  const hasGroups = state.groups.length > 0;

  // Enable apply button if we have groups - selections are pre-populated from file defaults
  // so user should be able to apply even without changing anything (to normalize all files in group)
  applyBtn.disabled = !hasGroups || state.isProcessing;
}

// Apply changes to all files
async function handleApplyChanges() {
  if (state.isProcessing) return;

  // Scroll to top so user can see progress and any errors/success messages
  window.scrollTo({ top: 0, behavior: "smooth" });

  state.isProcessing = true;
  updateApplyButton();
  hideError();
  hideSuccessMessage();
  showProgress(true, "Applying changes...");

  // Calculate total files
  let totalFiles = 0;
  for (const group of state.groups) {
    totalFiles += group.files.length;
  }

  let processedFiles = 0;
  let failedFiles = 0;
  const errors = [];

  try {
    for (const group of state.groups) {
      const selection = state.selections[group.id];
      if (!selection) continue;

      const keepAudio = state.trackKeep[group.id]?.audio || new Set();
      const keepSubtitle = state.trackKeep[group.id]?.subtitle || new Set();

      // Get track IDs to keep
      const audioTrackIds = Array.from(keepAudio);
      const subtitleTrackIds = Array.from(keepSubtitle);

      // Check if we need to remove tracks (remux) or just change defaults
      const needsRemux =
        audioTrackIds.length < group.audioTracks.length ||
        subtitleTrackIds.length < group.subtitleTracks.length;

      for (const file of group.files) {
        updateProgress(
          processedFiles + 1,
          totalFiles,
          `${needsRemux ? "Remuxing" : "Processing"}: ${file.filename}`,
        );

        try {
          let result;
          if (needsRemux) {
            // Use mkvmerge to remux with only selected tracks
            result = await pywebview.api.remux_file(
              file.path,
              audioTrackIds,
              subtitleTrackIds,
              selection.audioTrackId,
              selection.subtitleTrackId,
            );
          } else {
            // Just change defaults with mkvpropedit (fast)
            result = await pywebview.api.apply_track_defaults(
              file.path,
              selection.audioTrackId,
              selection.subtitleTrackId,
            );
          }

          if (!result.success) {
            failedFiles++;
            errors.push({ file: file.filename, error: result.error });
            console.error(`Error processing ${file.filename}:`, result.error);
          }
        } catch (error) {
          failedFiles++;
          errors.push({ file: file.filename, error: String(error) });
          console.error(`Exception processing ${file.filename}:`, error);
        }

        processedFiles++;
        updateProgress(
          processedFiles,
          totalFiles,
          `Processed: ${file.filename}`,
        );
      }
    }

    // Show completion message
    showProgress(false);

    if (failedFiles === 0) {
      showSuccessMessage(
        `Successfully updated ${totalFiles} file${totalFiles !== 1 ? "s" : ""}.`,
      );
    } else {
      // Build detailed error message with scrollable list
      const successCount = processedFiles - failedFiles;
      const summaryText = `${successCount}/${totalFiles} files updated successfully.`;
      const errorItems = errors.map((err) => {
        const filename = err.file.split(/[/\\]/).pop(); // Get just filename
        let reason = err.error;

        // Make error messages more user-friendly
        if (
          reason.includes("file structure issues") ||
          reason.includes("unknown exception")
        ) {
          reason =
            "File has structural issues. Try changing defaults without removing tracks.";
        }

        return { filename, reason };
      });

      showErrorWithList(summaryText, errorItems);
    }

    // Always refresh to show updated state, but preserve messages
    setTimeout(async () => {
      if (state.groups.length > 0) {
        const paths = [
          ...new Set(state.groups.flatMap((g) => g.files.map((f) => f.path))),
        ];
        if (paths.length > 0 && paths.length < 100) {
          // Refresh but preserve error/success messages
          await scanFiles(paths, true);
        }
      }
    }, 1000);
  } catch (error) {
    console.error("Error applying changes:", error);
    showError("Failed to apply changes: " + error);
    showProgress(false);
  }

  state.isProcessing = false;
  updateApplyButton();
}

// UI Helper Functions

function showProgress(show, message = "Processing...") {
  const container = document.getElementById("progress-container");
  const progressText = document.getElementById("progress-text");
  const progressBar = document.getElementById("progress-bar");

  if (show) {
    container.style.display = "block";
    progressText.textContent = message;
    progressBar.style.width = "0%";
  } else {
    container.style.display = "none";
  }
}

function showSuccessMessage(message) {
  // Create success container if it doesn't exist
  let container = document.getElementById("success-container");
  if (!container) {
    container = document.createElement("div");
    container.id = "success-container";
    container.className = "success-container";

    const errorContainer = document.getElementById("error-container");
    errorContainer.parentNode.insertBefore(
      container,
      errorContainer.nextSibling,
    );
  }

  container.innerHTML = `
    <span class="success-message">${escapeHtml(message)}</span>
    <button class="dismiss-btn" onclick="hideSuccessMessage()">✕</button>
  `;
  container.style.display = "flex";
}

function hideSuccessMessage() {
  const container = document.getElementById("success-container");
  if (container) {
    container.style.display = "none";
  }
}

function updateProgress(current, total, message) {
  const progressText = document.getElementById("progress-text");
  const progressBar = document.getElementById("progress-bar");
  const container = document.getElementById("progress-container");

  container.style.display = "block";
  progressText.textContent = message;

  if (total > 0) {
    const percent = Math.round((current / total) * 100);
    progressBar.style.width = `${percent}%`;
  }
}

function showError(message) {
  const container = document.getElementById("error-container");
  container.innerHTML = `
    <div class="error-header">
      <div class="error-title">
        <h3>Error</h3>
      </div>
      <button class="dismiss-btn" onclick="hideError()">✕</button>
    </div>
    <div class="error-list">
      <div class="error-list-items">
        <div class="error-list-item">
          <span class="error-reason">${escapeHtml(message)}</span>
        </div>
      </div>
    </div>
  `;
  container.style.display = "flex";
}

function showErrorWithList(summary, errorItems) {
  const container = document.getElementById("error-container");
  const itemsHtml = errorItems
    .map(
      (item) => `
      <div class="error-list-item">
        <span class="error-filename">${escapeHtml(item.filename)}</span>
        <span class="error-reason">${escapeHtml(item.reason)}</span>
      </div>
    `,
    )
    .join("");

  container.innerHTML = `
    <div class="error-header">
      <div class="error-title">
        <h3>${escapeHtml(summary)} <span class="error-count">${errorItems.length} file${errorItems.length !== 1 ? "s" : ""}</span> failed.</h3>
      </div>
      <button class="dismiss-btn" onclick="hideError()">✕</button>
    </div>
    <div class="error-list">
      <div class="error-list-header">
        <svg class="btn-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width: 14px; height: 14px; color: var(--error);">
          <circle cx="12" cy="12" r="10"></circle>
          <line x1="15" y1="9" x2="9" y2="15"></line>
          <line x1="9" y1="9" x2="15" y2="15"></line>
        </svg>
        Files that failed
      </div>
      <div class="error-list-items">
        ${itemsHtml}
      </div>
    </div>
  `;
  container.style.display = "flex";
}

function hideError() {
  const container = document.getElementById("error-container");
  container.style.display = "none";
}

function showPlaceholder() {
  document.getElementById("placeholder").style.display = "block";
  document.getElementById("apply-section").style.display = "none";
  document.getElementById("groups-container").innerHTML = "";
}

function hidePlaceholder() {
  document.getElementById("placeholder").style.display = "none";
}

function disableButtons(disabled) {
  document.getElementById("select-file-btn").disabled = disabled;
  document.getElementById("select-folder-btn").disabled = disabled;
  document.getElementById("apply-btn").disabled = disabled;
}

function escapeHtml(text) {
  if (text === null || text === undefined) return "";
  const div = document.createElement("div");
  div.textContent = String(text);
  return div.innerHTML.replaceAll('"', "&quot;");
}
