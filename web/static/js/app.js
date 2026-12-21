/**
 * 8MB Local Studio Frontend Logic
 * Real-time SSE progress streaming, budget calculator, trimming & Explorer integration.
 */

document.addEventListener('DOMContentLoaded', () => {
  // Elements
  const uploadSection = document.getElementById('uploadSection');
  const editorSection = document.getElementById('editorSection');
  const progressSection = document.getElementById('progressSection');
  const resultSection = document.getElementById('resultSection');

  const dropzone = document.getElementById('dropzone');
  const fileInput = document.getElementById('fileInput');
  const localPathInput = document.getElementById('localPathInput');
  const btnLoadPath = document.getElementById('btnLoadPath');
  const btnResetVideo = document.getElementById('btnResetVideo');

  const videoPreview = document.getElementById('videoPreview');
  const metaFilename = document.getElementById('metaFilename');
  const metaOriginalSize = document.getElementById('metaOriginalSize');
  const metaResolution = document.getElementById('metaResolution');
  const metaDuration = document.getElementById('metaDuration');

  const trimStart = document.getElementById('trimStart');
  const trimEnd = document.getElementById('trimEnd');
  const btnSetStart = document.getElementById('btnSetStart');
  const btnSetEnd = document.getElementById('btnSetEnd');
  const trimDurationLabel = document.getElementById('trimDurationLabel');

  const presetPills = document.querySelectorAll('.preset-pill');
  const customSizeInput = document.getElementById('customSizeInput');
  const resolutionSelect = document.getElementById('resolutionSelect');
  const muteAudioCheck = document.getElementById('muteAudioCheck');

  const budgetVideoBitrate = document.getElementById('budgetVideoBitrate');
  const budgetAudioBitrate = document.getElementById('budgetAudioBitrate');
  const budgetEstimatedSize = document.getElementById('budgetEstimatedSize');
  const budgetOutputDir = document.getElementById('budgetOutputDir');
  const btnCompress = document.getElementById('btnCompress');

  const progressStatusText = document.getElementById('progressStatusText');
  const progressBarFill = document.getElementById('progressBarFill');
  const metricPercent = document.getElementById('metricPercent');
  const metricSpeed = document.getElementById('metricSpeed');
  const metricEta = document.getElementById('metricEta');

  const resOriginalMb = document.getElementById('resOriginalMb');
  const resCompressedMb = document.getElementById('resCompressedMb');
  const resSavings = document.getElementById('resSavings');
  const btnDownload = document.getElementById('btnDownload');
  const btnRevealExplorer = document.getElementById('btnRevealExplorer');
  const btnCompressAnother = document.getElementById('btnCompressAnother');

  // Application State
  let currentFile = null;
  let currentTask = null;
  let activeEventSource = null;
  let selectedTargetMb = 8.0;

  // Check config for preloaded file (CLI / Open With) and output dir
  fetch('/api/config')
    .then(r => r.json())
    .then(config => {
      if (config.output_dir && budgetOutputDir) {
        budgetOutputDir.textContent = config.output_dir;
      }
      if (config.default_file) {
        loadLocalPath(config.default_file);
      }
    })
    .catch(() => {});

  // Drag & drop handlers
  ['dragenter', 'dragover'].forEach(eventName => {
    dropzone.addEventListener(eventName, (e) => {
      e.preventDefault();
      dropzone.classList.add('drag-over');
    });
  });

  ['dragleave', 'drop'].forEach(eventName => {
    dropzone.addEventListener(eventName, (e) => {
      e.preventDefault();
      dropzone.classList.remove('drag-over');
    });
  });

  dropzone.addEventListener('drop', (e) => {
    const files = e.dataTransfer.files;
    if (files.length > 0) {
      handleFileUpload(files[0]);
    }
  });

  fileInput.addEventListener('change', () => {
    if (fileInput.files.length > 0) {
      handleFileUpload(fileInput.files[0]);
    }
  });

  btnLoadPath.addEventListener('click', () => {
    const path = localPathInput.value.trim();
    if (path) {
      loadLocalPath(path);
    }
  });

  localPathInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      const path = localPathInput.value.trim();
      if (path) loadLocalPath(path);
    }
  });

  function handleFileUpload(file) {
    const formData = new FormData();
    formData.append('file', file);

    const originalTitle = dropzone.querySelector('.dropzone-title').textContent;
    dropzone.querySelector('.dropzone-title').textContent = 'Loading video file...';

    fetch('/api/upload', {
      method: 'POST',
      body: formData
    })
    .then(r => r.json())
    .then(data => {
      dropzone.querySelector('.dropzone-title').textContent = originalTitle;
      if (data.error) {
        alert(data.error);
        return;
      }
      // Set local blob preview for instant responsive playback
      videoPreview.src = URL.createObjectURL(file);
      setupEditor(data);
    })
    .catch(err => {
      dropzone.querySelector('.dropzone-title').textContent = originalTitle;
      alert('Upload failed: ' + err.message);
    });
  }

  function loadLocalPath(filepath) {
    btnLoadPath.textContent = 'Loading...';
    btnLoadPath.disabled = true;

    fetch('/api/probe-local', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ filepath })
    })
    .then(r => r.json())
    .then(data => {
      btnLoadPath.textContent = 'Load Video';
      btnLoadPath.disabled = false;
      if (data.error) {
        alert(data.error);
        return;
      }
      setupEditor(data);
    })
    .catch(err => {
      btnLoadPath.textContent = 'Load Video';
      btnLoadPath.disabled = false;
      alert('Failed to inspect video: ' + err.message);
    });
  }

  function setupEditor(info) {
    currentFile = info;

    metaFilename.textContent = info.filename;
    metaOriginalSize.textContent = `${info.size_mb} MB`;
    metaResolution.textContent = `${info.width}x${info.height}`;
    metaDuration.textContent = info.duration_str;

    trimStart.value = 0.0;
    trimEnd.value = info.duration;
    trimEnd.max = info.duration;
    updateTrimLabel();

    uploadSection.classList.add('hidden');
    resultSection.classList.add('hidden');
    progressSection.classList.add('hidden');
    editorSection.classList.remove('hidden');

    updateBudgetPreview();
  }

  btnResetVideo.addEventListener('click', () => {
    editorSection.classList.add('hidden');
    uploadSection.classList.remove('hidden');
    videoPreview.pause();
    videoPreview.src = '';
  });

  // Trimming controls
  btnSetStart.addEventListener('click', () => {
    if (videoPreview.currentTime !== undefined) {
      trimStart.value = videoPreview.currentTime.toFixed(1);
      updateTrimLabel();
      updateBudgetPreview();
    }
  });

  btnSetEnd.addEventListener('click', () => {
    if (videoPreview.currentTime !== undefined) {
      trimEnd.value = videoPreview.currentTime.toFixed(1);
      updateTrimLabel();
      updateBudgetPreview();
    }
  });

  trimStart.addEventListener('input', () => {
    updateTrimLabel();
    updateBudgetPreview();
  });

  trimEnd.addEventListener('input', () => {
    updateTrimLabel();
    updateBudgetPreview();
  });

  function getEffectiveDuration() {
    if (!currentFile) return 10.0;
    const start = parseFloat(trimStart.value) || 0.0;
    const end = parseFloat(trimEnd.value) || currentFile.duration;
    return Math.max(0.5, end - start);
  }

  function updateTrimLabel() {
    const dur = getEffectiveDuration();
    const mins = Math.floor(dur / 60);
    const secs = (dur % 60).toFixed(1);
    trimDurationLabel.textContent = `Clip Duration: ${mins.toString().padStart(2, '0')}:${secs.padStart(4, '0')}s`;
  }

  // Preset pill selection
  presetPills.forEach(pill => {
    pill.addEventListener('click', () => {
      presetPills.forEach(p => p.classList.remove('active'));
      pill.classList.add('active');
      customSizeInput.value = '';
      selectedTargetMb = parseFloat(pill.dataset.size);
      updateBudgetPreview();
    });
  });

  customSizeInput.addEventListener('input', () => {
    const val = parseFloat(customSizeInput.value);
    if (!isNaN(val) && val > 0) {
      presetPills.forEach(p => p.classList.remove('active'));
      selectedTargetMb = val;
      updateBudgetPreview();
    }
  });

  resolutionSelect.addEventListener('change', updateBudgetPreview);
  muteAudioCheck.addEventListener('change', updateBudgetPreview);

  function updateBudgetPreview() {
    if (!currentFile) return;

    const payload = {
      duration: getEffectiveDuration(),
      width: currentFile.width,
      height: currentFile.height,
      target_mb: selectedTargetMb,
      mute_audio: muteAudioCheck.checked,
      resolution: resolutionSelect.value
    };

    fetch('/api/preview-budget', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    })
    .then(r => r.json())
    .then(b => {
      budgetVideoBitrate.textContent = `${b.video_bitrate_kbps} kbps`;
      budgetAudioBitrate.textContent = b.audio_bitrate_kbps > 0 ? `${b.audio_bitrate_kbps} kbps` : 'Muted (0 kbps)';
      budgetEstimatedSize.textContent = `${selectedTargetMb} MB (${b.scale_label})`;
      btnCompress.querySelector('.btn-text').textContent = `Compress to ${selectedTargetMb} MB Now`;
    })
    .catch(() => {});
  }

  // Start Compression
  btnCompress.addEventListener('click', () => {
    if (!currentFile) return;

    const payload = {
      filepath: currentFile.filepath,
      target_mb: selectedTargetMb,
      start_time: parseFloat(trimStart.value) || 0.0,
      end_time: parseFloat(trimEnd.value) || currentFile.duration,
      mute_audio: muteAudioCheck.checked,
      resolution: resolutionSelect.value
    };

    editorSection.classList.add('hidden');
    progressSection.classList.remove('hidden');

    progressBarFill.style.width = '0%';
    metricPercent.textContent = '0.0%';
    metricSpeed.textContent = '0.0x';
    metricEta.textContent = '--:--';
    progressStatusText.textContent = 'Initializing 2-pass encoder...';

    fetch('/api/compress', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    })
    .then(r => r.json())
    .then(data => {
      if (data.error) {
        alert(data.error);
        editorSection.classList.remove('hidden');
        progressSection.classList.add('hidden');
        return;
      }
      currentTask = data.task_id;
      listenToProgress(data.task_id);
    })
    .catch(err => {
      alert('Error launching compression: ' + err.message);
      editorSection.classList.remove('hidden');
      progressSection.classList.add('hidden');
    });
  });

  function listenToProgress(taskId) {
    if (activeEventSource) {
      activeEventSource.close();
    }

    activeEventSource = new EventSource(`/api/progress/${taskId}`);

    activeEventSource.onmessage = (e) => {
      try {
        const msg = JSON.parse(e.data);

        if (msg.event === 'progress') {
          const pass = msg.pass_num;
          const total = msg.total_passes;
          const pct = msg.percent;

          // Composite overall percentage: Pass 1 accounts for 45%, Pass 2 for 55%
          const compositePct = pass === 1 ? (pct * 0.45) : (45 + pct * 0.55);

          progressBarFill.style.width = `${compositePct.toFixed(1)}%`;
          metricPercent.textContent = `${compositePct.toFixed(1)}%`;
          metricSpeed.textContent = msg.speed;
          metricEta.textContent = msg.eta;

          progressStatusText.textContent = pass === 1 
            ? `Running Pass 1 of 2: Motion & Bitrate Analysis (${pct.toFixed(0)}%)...`
            : `Running Pass 2 of 2: High-Quality Target Encoding (${pct.toFixed(0)}%)...`;
        }
        else if (msg.event === 'completed') {
          activeEventSource.close();
          showResult(taskId, msg);
        }
        else if (msg.event === 'error') {
          activeEventSource.close();
          alert('Compression error: ' + msg.error);
          progressSection.classList.add('hidden');
          editorSection.classList.remove('hidden');
        }
      } catch (err) {}
    };

    activeEventSource.onerror = () => {
      // Stream closed or error
    };
  }

  function showResult(taskId, data) {
    progressSection.classList.add('hidden');
    resultSection.classList.remove('hidden');

    resOriginalMb.textContent = `${data.original_mb} MB`;
    resCompressedMb.textContent = `${data.compressed_mb} MB`;
    resSavings.textContent = data.skipped ? 'SKIPPED' : `-${data.savings_percent}% SAVED`;

    // A skipped video was not re-encoded, so say that instead of "complete"
    resultSection.querySelector('.result-title').textContent =
      data.skipped ? 'Already Small Enough' : 'Compression Complete!';
    resultSection.querySelector('.result-subtitle').textContent = data.skipped
      ? 'This video is under your target size, so it was left as it is.'
      : 'Ready to send directly on Discord or embed anywhere.';
    btnDownload.textContent = data.skipped ? 'Download Original' : 'Download Compressed MP4';

    btnDownload.href = `/api/download/${taskId}`;

    btnRevealExplorer.onclick = () => {
      fetch(`/api/reveal/${taskId}`, { method: 'POST' });
    };
  }

  btnCompressAnother.addEventListener('click', () => {
    resultSection.classList.add('hidden');
    uploadSection.classList.remove('hidden');
    videoPreview.pause();
    videoPreview.src = '';
    currentFile = null;
    currentTask = null;
  });
});
