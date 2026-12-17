/* NEXORA Round 4 — open-source film pipeline controls. */
(() => {
  const state = { videoJob: null, videoProjectId: null, musicJob: null };
  const el = (tag, attrs = {}, text = "") => {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs)) {
      if (key === "className") node.className = value;
      else if (key === "type") node.type = value;
      else node.setAttribute(key, value);
    }
    if (text) node.textContent = text;
    return node;
  };
  const field = (parent, labelText, control) => {
    parent.appendChild(el("label", {}, labelText));
    parent.appendChild(control);
  };
  const status = (node, message) => { node.textContent = message; };
  const getProjectId = () => window.activeProjectId || (typeof activeProjectId !== "undefined" ? activeProjectId : null);
  const apiCall = (...args) => {
    if (typeof window.api === "function") return window.api(...args);
    if (typeof api === "function") return api(...args);
    throw new Error("Studio API client is not available.");
  };
  function buildPanel() {
    if (document.getElementById("round4PipelinePanel")) return;
    const anchor = document.getElementById("outputSettingsPanel") || document.getElementById("audioPanel");
    if (!anchor) return;
    const panel = el("section", {id:"round4PipelinePanel", className:"agent"});
    panel.style.cssText = "margin:16px 0;padding:18px;border:1px solid rgba(103,232,210,.34);border-radius:15px;background:linear-gradient(145deg,rgba(21,43,55,.9),rgba(15,24,42,.96))";
    panel.appendChild(el("strong", {}, "ROUND 4 · AI FILM PIPELINE"));
    panel.appendChild(el("p", {className:"muted"}, "Wan video · Kokoro voice · ACE-Step music · Final MP4. AI engines require your operator-configured private endpoints. No paid provider fallback."));
    const scene = el("select", {id:"round4Scene"});
    scene.appendChild(new Option("Choose a scene", ""));
    const original = document.getElementById("generationScene");
    if (original) for (const option of original.options) scene.appendChild(new Option(option.text, option.value));
    field(panel, "Scene for AI video (add a scene image for image-to-video)", scene);
    const videoPrompt = el("textarea", {id:"round4VideoPrompt", maxlength:"3000", placeholder:"Describe the scene motion and camera movement..."});
    field(panel, "Video prompt", videoPrompt);
    const workerCheck = el("button", {type:"button", className:"secondary"}, "Test Wan Worker");
    const videoButton = el("button", {type:"button"}, "Generate AI Video");
    const videoPoll = el("button", {type:"button", className:"secondary"}, "Check Video Job");
    const videoRetry = el("button", {type:"button", className:"secondary"}, "Retry Failed Video");
    const resumeVideoButton = el("button", {type:"button", className:"secondary"}, "Resume Recent Video Job");
    videoPoll.disabled = true;
    videoRetry.disabled = true;
    panel.append(workerCheck, videoButton, videoPoll, videoRetry, resumeVideoButton);
    const videoStatus = el("div", {className:"muted", role:"status"}, "No video job started.");
    panel.appendChild(videoStatus);
    workerCheck.addEventListener("click", async () => {
      const id = getProjectId();
      if (!id) return status(videoStatus, "Open a project before checking the Wan worker.");
      status(videoStatus, "Checking private Wan worker, GPU and workflow configuration...");
      try {
        const result = await apiCall("/projects/" + encodeURIComponent(id) + "/ai/video-worker/readiness");
        if (result.status === "kaggle_pull_mode") {
          if (result.worker_connected) {
            status(videoStatus, "Kaggle GPU worker online · " + (result.worker_status || "idle") + " · heartbeat received. A real generation test is still required.");
          } else {
            status(videoStatus, "Kaggle pull-worker mode is enabled, but no live worker heartbeat is detected. Start notebook Section 10 with this project's ID and owner token.");
          }
        } else if (result.status === "preflight_passed") {
          status(videoStatus, "Worker reachable · GPU detected (" + result.gpu_count + ") · workflow nodes and selected model files found · queue " + result.queue_running + " running / " + result.queue_pending + " pending. A real generation test is still required; weights and video output are not yet verified.");
        } else {
          const missingNodes = (result.missing_nodes || []).join(", ");
          const missingModels = (result.missing_models || []).map(item => item.selected).join(", ");
          const unverifiedModels = (result.unverified_models || []).map(item => item.selected || item.reason).join(", ");
          const workflowErrors = (result.workflow_config_errors || []).join(" ");
          const detail = missingNodes ? " Missing nodes: " + missingNodes + "." : (workflowErrors ? " Workflow setup: " + workflowErrors : (missingModels ? " Missing model files: " + missingModels + "." : (unverifiedModels ? " Model selection not verifiable: " + unverifiedModels + "." : "")));
          status(videoStatus, "Worker preflight blocked: " + result.status + "." + detail + " No video job was submitted.");
        }
      } catch (error) { status(videoStatus, "Worker preflight failed: " + error.message); }
    });
    videoButton.addEventListener("click", async () => {
      const id = getProjectId(), sceneNumber = Number(scene.value), prompt = videoPrompt.value.trim();
      if (!id || !sceneNumber || prompt.length < 3) return status(videoStatus, "Project, scene and video prompt are required.");
      status(videoStatus, "Submitting video job to the private Wan worker...");
      try {
        const result = await apiCall("/projects/" + encodeURIComponent(id) + "/ai/video", {
          method:"POST", headers:{"Content-Type":"application/json"},
          body:JSON.stringify({scene_number:sceneNumber,prompt})
        });
        state.videoJob = result.request_id;
        state.videoProjectId = id;
        videoPoll.disabled = false;
        videoRetry.disabled = true;
        status(videoStatus, "Video job queued: " + result.request_id);
      } catch (error) { status(videoStatus, "Video request failed: " + error.message); }
    });
    videoPoll.addEventListener("click", async () => {
      const id = getProjectId();
      if (!id || !state.videoJob || state.videoProjectId !== id) return;
      status(videoStatus, "Checking Wan video output...");
      try {
        const result = await apiCall("/projects/" + encodeURIComponent(id) + "/ai/video/" + encodeURIComponent(state.videoJob));
        if (result.status === "completed") {
          status(videoStatus, "AI video saved and attached to Scene " + result.scene + ".");
          videoPoll.disabled = true;
          if (typeof loadProjects === "function") await loadProjects();
        } else if (result.status === "failed") {
          videoRetry.disabled = false;
          status(videoStatus, "Video job failed. You can retry this saved prompt.");
        } else status(videoStatus, "Video worker status: " + result.status + ". Check again shortly.");
      } catch (error) {
        let failed = false;
        try {
          const jobs = await apiCall("/projects/" + encodeURIComponent(id) + "/ai/film/jobs");
          const saved = (jobs.jobs || []).find(item => item.request_id === state.videoJob && item.capability === "video");
          failed = Boolean(saved && saved.status === "failed");
        } catch (_) {}
        videoRetry.disabled = !failed;
        status(videoStatus, failed
          ? "Video generation failed. The saved job can be retried."
          : "Video status check failed: " + error.message);
      }
    });
    videoRetry.addEventListener("click", async () => {
      const id = getProjectId();
      if (!id || !state.videoJob) return;
      status(videoStatus, "Submitting a retry to the private Wan worker...");
      try {
        const result = await apiCall("/projects/" + encodeURIComponent(id) + "/ai/video/" + encodeURIComponent(state.videoJob) + "/retry", {method:"POST"});
        videoRetry.disabled = true;
        videoPoll.disabled = false;
        status(videoStatus, "Retry queued · attempt " + result.attempt_count + "/3.");
      } catch (error) { status(videoStatus, "Video retry failed: " + error.message); }
    });

    const restoreRecentVideoJob = async () => {
      const id = getProjectId();
      if (!id) return;
      try {
        const result = await apiCall("/projects/" + encodeURIComponent(id) + "/ai/film/jobs");
        state.videoJob = null;
        state.videoProjectId = id;
        videoPoll.disabled = true;
        videoRetry.disabled = true;
        const latest = [...(result.jobs || [])].reverse().find(item =>
          item.capability === "video" && ["queued", "processing", "failed"].includes(item.status)
        );
        if (!latest) return;
        state.videoJob = latest.request_id;
        state.videoProjectId = id;
        videoPoll.disabled = false;
        videoRetry.disabled = latest.status !== "failed";
        status(videoStatus, latest.status === "failed"
          ? "Restored a previous failed Wan job. Retry is available."
          : "Restored a previous Wan job (" + latest.status + "). Check its status to continue.");
      } catch (error) {
        status(videoStatus, "Could not restore previous video jobs: " + error.message);
      }
    };
    resumeVideoButton.addEventListener("click", restoreRecentVideoJob);
    panel.appendChild(el("hr"));
    const voiceText = el("textarea", {id:"round4VoiceText", maxlength:"4000", placeholder:"Paste the narration text for the voiceover..."});
    field(panel, "Voiceover text", voiceText);
    const voiceId = el("input", {id:"round4VoiceId", maxlength:"80", placeholder:"Installed Kokoro voice ID"});
    field(panel, "Kokoro voice ID", voiceId);
    const voiceButton = el("button", {type:"button"}, "Generate Voiceover");
    panel.appendChild(voiceButton);
    const voiceStatus = el("div", {className:"muted", role:"status"}, "Kokoro voice pack must be installed on the private endpoint.");
    panel.appendChild(voiceStatus);
    voiceButton.addEventListener("click", async () => {
      const id = getProjectId(), text = voiceText.value.trim(), voice = voiceId.value.trim();
      if (!id || !text) return status(voiceStatus, "Project and narration text are required.");
      status(voiceStatus, "Generating voiceover on the private Kokoro endpoint...");
      try {
        await apiCall("/projects/" + encodeURIComponent(id) + "/ai/voice", {
          method:"POST", headers:{"Content-Type":"application/json"},
          body:JSON.stringify({text,voice:voice || null})
        });
        status(voiceStatus, "Voiceover generated and saved to project audio.");
        if (typeof loadProjects === "function") await loadProjects();
      } catch (error) { status(voiceStatus, "Voice generation failed: " + error.message); }
    });

    panel.appendChild(el("hr"));
    const musicPrompt = el("textarea", {id:"round4MusicPrompt", maxlength:"2000", placeholder:"Describe an original instrumental soundtrack..."});
    field(panel, "Original music prompt", musicPrompt);
    const duration = el("input", {id:"round4MusicDuration", type:"number", min:"10", max:"180", value:"30"});
    field(panel, "Music duration (10–180 seconds)", duration);
    const musicButton = el("button", {type:"button"}, "Generate AI Music");
    const musicPoll = el("button", {type:"button", className:"secondary"}, "Check Music Job");
    musicPoll.disabled = true;
    panel.append(musicButton, musicPoll);
    const musicStatus = el("div", {className:"muted", role:"status"}, "ACE-Step worker must be configured by the operator.");
    panel.appendChild(musicStatus);
    musicButton.addEventListener("click", async () => {
      const id = getProjectId(), prompt = musicPrompt.value.trim(), seconds = Number(duration.value || 30);
      if (!id || prompt.length < 3 || seconds < 10 || seconds > 180) return status(musicStatus, "Project, prompt and valid duration are required.");
      status(musicStatus, "Submitting original music job...");
      try {
        const result = await apiCall("/projects/" + encodeURIComponent(id) + "/ai/music", {
          method:"POST", headers:{"Content-Type":"application/json"},
          body:JSON.stringify({prompt,duration_seconds:seconds})
        });
        state.musicJob = result.request_id;
        musicPoll.disabled = false;
        status(musicStatus, "Music job queued: " + result.request_id);
      } catch (error) { status(musicStatus, "Music request failed: " + error.message); }
    });
    musicPoll.addEventListener("click", async () => {
      const id = getProjectId();
      if (!id || !state.musicJob) return;
      status(musicStatus, "Checking ACE-Step output...");
      try {
        const result = await apiCall("/projects/" + encodeURIComponent(id) + "/ai/music/" + encodeURIComponent(state.musicJob));
        if (result.status === "completed") {
          status(musicStatus, "Music generated and saved to project audio.");
          musicPoll.disabled = true;
          if (typeof loadProjects === "function") await loadProjects();
        } else status(musicStatus, "Music worker status: " + result.status + ". Check again shortly.");
      } catch (error) { status(musicStatus, "Music status failed: " + error.message); }
    });

    panel.appendChild(el("hr"));

    panel.appendChild(el("hr"));
    panel.appendChild(el("strong", {}, "FINAL CHALLENGE · Film Production & MP4 Quality Check"));
    panel.appendChild(el("p", {className:"muted"}, "Check every scene asset first. Finalize creates the MP4 with FFmpeg and verifies its video/audio streams using ffprobe before reporting success."));
    const finalReadinessButton = el("button", {type:"button", className:"secondary"}, "Check Final Film Readiness");
    const finalizeButton = el("button", {type:"button"}, "Render & Verify Final MP4");
    const finalStatus = el("div", {className:"muted", role:"status"}, "Final film has not been checked.");
    const finalLink = el("div", {className:"muted"});
    panel.append(finalReadinessButton, finalizeButton, finalStatus, finalLink);
    const renderOptions = () => ({
      include_audio: document.getElementById("includeAudio")?.value !== "false",
      video_style: document.getElementById("videoStyle")?.value || "cinematic",
      platform_format: document.getElementById("platformFormat")?.value || "youtube_standard",
      burn_subtitles: Boolean(document.getElementById("burnSubtitles")?.checked)
    });
    const readinessText = result => {
      const warnings = (result.warnings || []).join(" ");
      return "Readiness: " + result.status + " · " + result.output_mode +
        " · scenes " + result.scene_count + " · motion-video scenes " + result.video_scene_count +
        " · still-image scenes " + result.image_scene_count +
        " · duration " + result.duration_seconds + "s." +
        (result.missing_scene_numbers?.length ? " Missing visual assets in scenes: " + result.missing_scene_numbers.join(", ") + "." : "") +
        (warnings ? " " + warnings : "");
    };
    finalReadinessButton.addEventListener("click", async () => {
      const id = getProjectId();
      if (!id) return status(finalStatus, "Open a project before checking final film readiness.");
      finalReadinessButton.disabled = true;
      status(finalStatus, "Checking scene assets, audio tracks and subtitles...");
      finalLink.replaceChildren();
      try {
        const options = renderOptions();
        const result = await apiCall("/projects/" + encodeURIComponent(id) + "/render/readiness?include_audio=" + String(options.include_audio));
        status(finalStatus, readinessText(result));
        finalizeButton.disabled = !result.can_render;
      } catch (error) {
        status(finalStatus, "Final film readiness check failed: " + error.message);
        finalizeButton.disabled = true;
      } finally { finalReadinessButton.disabled = false; }
    });
    finalizeButton.addEventListener("click", async () => {
      const id = getProjectId();
      if (!id) return status(finalStatus, "Open a project before finalizing the film.");
      finalizeButton.disabled = true;
      status(finalStatus, "Rendering final MP4 with FFmpeg, then checking its streams with ffprobe...");
      finalLink.replaceChildren();
      try {
        const result = await apiCall("/projects/" + encodeURIComponent(id) + "/finalize", {
          method:"POST", headers:{"Content-Type":"application/json"},
          body:JSON.stringify(renderOptions())
        });
        const check = result.verification || {};
        status(finalStatus, "FINAL MP4 VERIFIED · " + result.output_mode +
          " · " + check.width + "×" + check.height +
          " · " + check.duration_seconds + "s · " + check.video_codec +
          " · audio " + (check.has_audio ? "included" : "not included") +
          " · " + result.size_bytes + " bytes.");
        const link = el("a", {href:result.file, target:"_blank", rel:"noopener"}, "Open verified MP4");
        link.style.cssText = "display:inline-block;margin-top:8px;color:#67e8d2;font-weight:700";
        finalLink.appendChild(link);
        if (typeof loadProjects === "function") await loadProjects();
      } catch (error) {
        status(finalStatus, "Final MP4 was not accepted: " + error.message);
        finalizeButton.disabled = false;
      }
    });
    finalizeButton.disabled = true;
    const subtitle = el("p", {className:"muted"}, "Next: generate or review the script and scene subtitles, then use the Studio's Export Video control below. Existing renderer combines scene clips, voiceover, music and optional burned-in subtitles.");
    panel.appendChild(subtitle);
    anchor.parentNode.insertBefore(panel, anchor);
    void restoreRecentVideoJob();
    const paidPanel = document.getElementById("aiGenerationPanel");
    if (paidPanel) paidPanel.hidden = true;
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", buildPanel);
  else buildPanel();
  const observer = new MutationObserver(buildPanel);
  observer.observe(document.documentElement, {childList:true,subtree:true});
})();
