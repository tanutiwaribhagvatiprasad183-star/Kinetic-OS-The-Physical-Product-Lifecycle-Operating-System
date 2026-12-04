/**
 * Kinetic OS – Page Controllers for Full-Stack Exhibition Flows
 */
(function (global) {
  "use strict";

  var API = global.KineticAPI;
  var esc = API.esc;

  function setText(id, val) {
    var el = document.getElementById(id);
    if (el) el.textContent = val;
  }

  function val(id) {
    var el = document.getElementById(id);
    return el ? el.value : "";
  }

  /* ========================================================================
     1. Exhibition Overview & Control Tower (index.html)
     ======================================================================== */
  async function initHome() {
    try {
      var dash = await API.requestJSON("/api/dashboard");
      setText("kpi-assets", dash.assets_count);
      setText("kpi-requests", dash.requests_total);
      setText("kpi-completed", dash.status_counts.COMPLETED || 0);
      setText("kpi-techs", dash.technicians_active);
      setText("kpi-parts", dash.parts_available);

      var requests = await API.requestJSON("/api/requests");
      var tbody = document.getElementById("home-requests-body");
      if (tbody) {
        tbody.innerHTML = requests.slice(0, 6).map(function (r) {
          return (
            "<tr>" +
            '<td class="mono"><strong>' + esc(r.id) + "</strong></td>" +
            "<td>" + esc(r.customer_name) + '<div class="form-hint">' + esc(r.society_name) + "</div></td>" +
            "<td>" + esc(r.brand_name + " " + r.model) + '<div class="form-hint mono">' + esc(r.serial_number) + "</div></td>" +
            "<td>" + API.gateBadge(r.confidence_tier) + "</td>" +
            "<td>" + API.leiBadge(r.lei_decision, r.lei_score) + "</td>" +
            "<td>" + API.statusBadge(r.status) + "</td>" +
            '<td><a class="btn btn-soft btn-sm" href="passport.html?uuid=' + encodeURIComponent(r.asset_uuid) + '">DPP</a></td>' +
            "</tr>"
          );
        }).join("");
      }

      var logs = await API.requestJSON("/api/whatsapp-logs");
      var waEl = document.getElementById("whatsapp-feed");
      if (waEl) {
        waEl.innerHTML = logs.slice(0, 5).map(function (l) {
          return (
            '<div class="timeline-item">' +
            '<div class="timeline-top"><strong>' + esc(l.template_name) + '</strong><span class="mono form-hint">' + esc(l.recipient_phone) + "</span></div>" +
            '<p style="font-size:0.85rem;">' + esc(l.message_body) + "</p>" +
            '<div class="form-hint" style="margin-top:0.25rem;">' + esc(l.created_at) + "</div>" +
            "</div>"
          );
        }).join("");
      }
    } catch (err) {
      API.showToast("Failed to load dashboard: " + err.message);
    }

    var authForm = document.getElementById("otp-auth-form");
    if (authForm) {
      authForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        try {
          var res = await API.requestJSON("/api/auth/otp", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ role: val("auth-role"), phone: val("auth-phone") }),
          });
          document.getElementById("auth-result").innerHTML =
            '<div class="alert success">Authenticated as <strong>' + esc(res.user.name) + "</strong> (Role: <code>" + esc(res.role) + "</code> · Token: <span class=\"mono\">" + esc(res.token) + "</span>)</div>";
          API.showToast("OTP Login verified for " + res.role);
        } catch (err) {
          API.showToast(err.message);
        }
      });
    }
  }

  /* ========================================================================
     2. Asset Registration & OCR Intake (register.html)
     ======================================================================== */
  async function initRegister() {
    var societies = await API.requestJSON("/api/societies");
    var users = await API.requestJSON("/api/users");

    var socSel = document.getElementById("reg-society");
    if (socSel) {
      socSel.innerHTML = societies.map(function (s) {
        return '<option value="' + esc(s.id) + '">' + esc(s.name + " (" + s.city + ")") + "</option>";
      }).join("");
    }

    var userSel = document.getElementById("reg-user");
    if (userSel) {
      userSel.innerHTML = users.filter(function (u) { return u.role === "customer"; }).map(function (u) {
        return '<option value="' + esc(u.id) + '">' + esc(u.name + " · " + u.phone) + "</option>";
      }).join("");
    }

    async function loadAssets() {
      var assets = await API.requestJSON("/api/assets");
      var tbody = document.getElementById("assets-table-body");
      setText("asset-count-badge", assets.length + " Assets in DB");
      if (!tbody) return;
      tbody.innerHTML = assets.map(function (a) {
        return (
          "<tr>" +
          '<td><strong>' + esc(a.brand_name + " " + a.model) + '</strong><div class="form-hint mono">' + esc(a.asset_uuid) + "</div></td>" +
          '<td class="mono">' + esc(a.serial_number) + '<div class="form-hint">Mfg ' + esc(a.mfg_year) + "</div></td>" +
          "<td>" + esc(a.owner_name) + '<div class="form-hint">' + esc(a.society_name) + "</div></td>" +
          '<td><span class="badge ' + (a.health_score >= 75 ? "badge-green" : "badge-amber") + '">' + esc(a.health_score) + "/100</span></td>" +
          '<td><div class="toolbar-group">' +
          '<a class="btn btn-soft btn-sm" href="passport.html?uuid=' + encodeURIComponent(a.asset_uuid) + '">Passport</a>' +
          '<a class="btn btn-secondary btn-sm" href="diagnostics.html?uuid=' + encodeURIComponent(a.asset_uuid) + '">Diagnose</a>' +
          "</div></td>" +
          "</tr>"
        );
      }).join("");
    }

    var ocrBtn = document.getElementById("run-ocr-btn");
    if (ocrBtn) {
      ocrBtn.addEventListener("click", async function () {
        var fileInput = document.getElementById("ocr-file");
        var hint = val("ocr-hint");
        try {
          var res;
          if (fileInput && fileInput.files && fileInput.files[0]) {
            var fd = new FormData();
            fd.append("file", fileInput.files[0]);
            fd.append("hint", hint);
            res = await API.requestJSON("/api/ocr/nameplate", { method: "POST", body: fd });
          } else {
            res = await API.requestJSON("/api/ocr/nameplate", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ hint: hint || "Daikin FTKM50TV16U 2024" }),
            });
          }
          document.getElementById("reg-brand").value = res.extracted.brand_name;
          document.getElementById("reg-model").value = res.extracted.model;
          document.getElementById("reg-serial").value = res.extracted.serial_number;
          document.getElementById("reg-year").value = res.extracted.mfg_year;
          document.getElementById("ocr-feedback").innerHTML =
            '<div class="alert success"><strong>OCR Extracted (' + esc(res.confidence) + "% confidence):</strong> " +
            esc(res.extracted.brand_name + " " + res.extracted.model + " · " + res.extracted.serial_number) + "</div>";
          API.showToast("Nameplate OCR fields populated.");
        } catch (err) {
          API.showToast(err.message);
        }
      });
    }

    var regForm = document.getElementById("asset-register-form");
    if (regForm) {
      regForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        try {
          var res = await API.requestJSON("/api/assets", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              user_id: val("reg-user"),
              society_id: val("reg-society"),
              brand_name: val("reg-brand"),
              appliance_type: val("reg-type"),
              model: val("reg-model"),
              serial_number: val("reg-serial"),
              mfg_year: parseInt(val("reg-year"), 10) || 2024,
            }),
          });
          document.getElementById("reg-feedback").innerHTML =
            '<div class="alert success"><strong>Asset Created!</strong> UUID: <span class="mono">' + esc(res.asset_uuid) +
            '</span> · SHA-256 Hash: <span class="mono">' + esc(res.dpp_hash.slice(0, 16)) + '...</span> ' +
            '<a class="btn btn-primary btn-sm" style="margin-left:0.5rem;" href="passport.html?uuid=' + encodeURIComponent(res.asset_uuid) + '">Inspect DPP</a></div>';
          regForm.reset();
          await loadAssets();
          API.showToast("Digital Product Passport issued!");
        } catch (err) {
          document.getElementById("reg-feedback").innerHTML = '<div class="alert error">' + esc(err.message) + "</div>";
          API.showToast(err.message);
        }
      });
    }

    await loadAssets();
  }

  /* ========================================================================
     3. Multi-Modal AI Diagnostic Triage & Booking (diagnostics.html)
     ======================================================================== */
  async function initDiagnostics() {
    var assets = await API.requestJSON("/api/assets");
    var assetSel = document.getElementById("diag-asset");
    if (assetSel) {
      assetSel.innerHTML = assets.map(function (a) {
        return '<option value="' + esc(a.asset_uuid) + '">' + esc(a.brand_name + " " + a.model + " (" + a.serial_number + ") · " + a.owner_name) + "</option>";
      }).join("");
      var params = new URLSearchParams(window.location.search);
      var preUuid = params.get("uuid");
      if (preUuid) assetSel.value = preUuid;
    }

    var chips = document.querySelectorAll(".symptom-chip");
    chips.forEach(function (chip) {
      chip.addEventListener("click", function () {
        chips.forEach(function (c) { c.classList.remove("selected"); });
        chip.classList.add("selected");
        document.getElementById("diag-symptom").value = chip.getAttribute("data-symptom");
        document.getElementById("diag-desc").value = chip.getAttribute("data-desc");
      });
    });

    async function renderRequestsQueue() {
      var list = await API.requestJSON("/api/requests");
      var container = document.getElementById("diag-requests-list");
      if (!container) return;

      container.innerHTML = list.map(function (r) {
        var ai = r.ai_module_results;
        var aiHtml = '<div class="alert">AI Triage job queued / running asynchronously...</div>';
        if (ai) {
          aiHtml =
            '<div class="grid-5" style="margin:0.75rem 0;">' +
            '<div class="ai-module-card"><h4>1. Acoustic (MFCC+CNN)</h4><p><strong>' + esc(ai.acoustic_diagnosis.class) + "</strong><br/>Conf: " + esc(ai.acoustic_diagnosis.confidence) + "%</p></div>" +
            '<div class="ai-module-card"><h4>2. Visual (YOLOv8)</h4><p>' + esc(ai.visual_pcb_triage.fault) + "<br/>Conf: " + esc(ai.visual_pcb_triage.confidence) + "%</p></div>" +
            '<div class="ai-module-card"><h4>3. OCR (Donut/TrOCR)</h4><p>' + esc(ai.invoice_ocr.brand + " " + ai.invoice_ocr.serial) + "<br/>Conf: " + esc(ai.invoice_ocr.confidence) + "%</p></div>" +
            '<div class="ai-module-card"><h4>4. Weibull Failure Risk</h4><p>60-Day Risk: <strong>' + esc(ai.predictive_failure.risk_60d_pct) + "%</strong><br/>Health: " + esc(ai.predictive_failure.health_score) + "/100</p></div>" +
            '<div class="ai-module-card"><h4>5. Dynamic Rate Card</h4><p>Fair Band: <strong>&#8377;' + esc(ai.dynamic_pricing.fair_price_min + "–" + ai.dynamic_pricing.fair_price_max) + "</strong><br/>3% Reserve: &#8377;" + esc(ai.dynamic_pricing.warranty_reserve_3pct) + "</p></div>" +
            "</div>" +
            '<div class="form-hint" style="margin-bottom:0.6rem;"><strong>Confidence Gate Rule:</strong> ' + esc(ai.confidence_gate.action) + " · Recommended SKU: <span class=\"mono\">" + esc(r.recommended_sku) + "</span> (MRP &#8377;" + esc(ai.dynamic_pricing.part_mrp) + " vs Platform &#8377;" + esc(ai.dynamic_pricing.part_platform) + ")</div>";
        }

        var allocBtn = (!r.technician_id && r.ai_job_status === "COMPLETED")
          ? '<button type="button" class="btn btn-primary btn-sm alloc-tech-btn" data-id="' + esc(r.id) + '">Allocate Technician (Merit Index)</button>'
          : "";

        var techInfo = r.technician_name
          ? '<span class="badge badge-blue">Tech: ' + esc(r.technician_name + " (" + r.technician_skill + " · Merit " + r.technician_merit + ")") + '</span> <span class="mono form-hint">Proxy: ' + esc(r.masked_call_proxy) + "</span>"
          : "";

        var otpHtml = (!r.part_approved && r.ai_job_status === "COMPLETED")
          ? '<div class="toolbar-group" style="margin-top:0.5rem;">' +
            '<input type="text" class="form-control part-otp-input" data-id="' + esc(r.id) + '" placeholder="Part OTP (demo: ' + esc(r.part_approval_otp) + ')" style="width:200px;" />' +
            '<button type="button" class="btn btn-soft btn-sm approve-part-btn" data-id="' + esc(r.id) + '">Approve Part via OTP</button>' +
            "</div>"
          : (r.part_approved ? '<span class="badge badge-green">Part Price OTP Approved</span>' : "");

        return (
          '<article class="timeline-item">' +
          '<div class="timeline-top">' +
          '<div><strong class="mono">' + esc(r.id) + "</strong> · <strong>" + esc(r.symptom) + "</strong> · " + esc(r.brand_name + " " + r.model) + "</div>" +
          '<div class="toolbar-group">' + API.gateBadge(r.confidence_tier) + " " + API.leiBadge(r.lei_decision, r.lei_score) + " " + API.statusBadge(r.status) + "</div>" +
          "</div>" +
          '<p style="font-size:0.86rem;color:var(--text-muted);">' + esc(r.problem_description) + "</p>" +
          aiHtml +
          '<div class="toolbar-group" style="margin-top:0.5rem;">' + allocBtn + techInfo + otpHtml + "</div>" +
          '<div id="alloc-result-' + esc(r.id) + '" style="margin-top:0.5rem;"></div>' +
          "</article>"
        );
      }).join("");

      container.querySelectorAll(".alloc-tech-btn").forEach(function (btn) {
        btn.addEventListener("click", async function () {
          var id = btn.getAttribute("data-id");
          try {
            var res = await API.requestJSON("/api/requests/" + encodeURIComponent(id) + "/allocate", { method: "POST" });
            API.showToast("Assigned " + res.assigned.name + " (" + res.assigned.skill_level + ")");
            await renderRequestsQueue();
          } catch (err) {
            API.showToast(err.message);
          }
        });
      });

      container.querySelectorAll(".approve-part-btn").forEach(function (btn) {
        btn.addEventListener("click", async function () {
          var id = btn.getAttribute("data-id");
          var inp = container.querySelector('.part-otp-input[data-id="' + id + '"]');
          try {
            await API.requestJSON("/api/requests/" + encodeURIComponent(id) + "/approve-part", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ otp: inp ? inp.value : "" }),
            });
            API.showToast("Part approved via customer OTP!");
            await renderRequestsQueue();
          } catch (err) {
            API.showToast(err.message);
          }
        });
      });
    }

    var diagForm = document.getElementById("diag-form");
    if (diagForm) {
      diagForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        var fd = new FormData();
        fd.append("asset_uuid", val("diag-asset"));
        fd.append("symptom", val("diag-symptom"));
        fd.append("problem_description", val("diag-desc"));
        var audioInput = document.getElementById("diag-audio");
        var photoInput = document.getElementById("diag-photo");
        if (audioInput && audioInput.files[0]) fd.append("audio", audioInput.files[0]);
        if (photoInput && photoInput.files[0]) fd.append("photo", photoInput.files[0]);

        try {
          var submitted = await API.requestJSON("/api/requests", { method: "POST", body: fd });
          document.getElementById("diag-feedback").innerHTML =
            '<div class="alert"><strong>Non-Blocking Intake (202 Accepted):</strong> Request <span class="mono">' + esc(submitted.request_id) +
            '</span> created; AI job <span class="mono">' + esc(submitted.job_id) +
            "</span> running in async worker... (Part OTP: <strong>" + esc(submitted.part_approval_otp) +
            "</strong> · Final Close OTP: <strong>" + esc(submitted.final_otp) + "</strong>)</div>";
          API.showToast("AI Job " + submitted.job_id + " enqueued! Polling worker...");

          // Poll non-blocking AI job until worker writes result
          var jobId = submitted.job_id;
          var attempts = 0;
          var poller = setInterval(async function () {
            attempts += 1;
            try {
              var jobData = await API.requestJSON("/api/jobs/" + encodeURIComponent(jobId));
              if (jobData.job.status === "COMPLETED" || attempts > 15) {
                clearInterval(poller);
                document.getElementById("diag-feedback").innerHTML =
                  '<div class="alert success"><strong>AI Triage Complete!</strong> Confidence: <strong>' +
                  esc(jobData.request.ai_confidence) + "% (" + esc(jobData.request.confidence_tier) +
                  ")</strong> · LEI: <strong>" + esc(jobData.request.lei_score) + " (" + esc(jobData.request.lei_decision) +
                  ")</strong> · Part OTP: <strong>" + esc(submitted.part_approval_otp) +
                  "</strong> · Final OTP: <strong>" + esc(submitted.final_otp) + "</strong></div>";
                await renderRequestsQueue();
              }
            } catch (_) {
              clearInterval(poller);
            }
          }, 600);
        } catch (err) {
          API.showToast(err.message);
        }
      });
    }

    await renderRequestsQueue();
  }

  /* ========================================================================
     4. Technician Field Execution & Verification (technician.html)
     ======================================================================== */
  async function initTechnician() {
    var requestsCache = [];

    async function loadAll() {
      requestsCache = await API.requestJSON("/api/requests");
      var parts = await API.requestJSON("/api/spare-parts");
      var techs = await API.requestJSON("/api/technicians");

      var reqSel = document.getElementById("tech-request-select");
      if (reqSel) {
        var current = reqSel.value;
        reqSel.innerHTML = requestsCache.map(function (r) {
          return '<option value="' + esc(r.id) + '">' + esc(r.id + " · " + r.brand_name + " (" + r.status + ") · Tech: " + (r.technician_name || "Unassigned")) + "</option>";
        }).join("");
        if (current) reqSel.value = current;
      }

      var partCatalogBody = document.getElementById("spare-parts-body");
      if (partCatalogBody) {
        partCatalogBody.innerHTML = parts.map(function (p) {
          return (
            "<tr>" +
            '<td class="mono"><strong>' + esc(p.barcode_datamatrix) + "</strong></td>" +
            "<td>" + esc(p.oem_brand + " · " + p.part_name) + '<div class="form-hint mono">' + esc(p.sku) + "</div></td>" +
            "<td>&#8377;" + esc(p.platform_price) + ' <span class="form-hint">(MRP &#8377;' + esc(p.mrp) + ")</span></td>" +
            "<td>" + (p.consumed ? '<span class="badge badge-red">CONSUMED</span>' : '<span class="badge badge-green">AVAILABLE</span>') + "</td>" +
            '<td><button type="button" class="btn btn-soft btn-sm fill-barcode-btn" data-code="' + esc(p.barcode_datamatrix) + '">Use Code</button></td>' +
            "</tr>"
          );
        }).join("");

        partCatalogBody.querySelectorAll(".fill-barcode-btn").forEach(function (b) {
          b.addEventListener("click", function () {
            document.getElementById("scan-barcode-input").value = b.getAttribute("data-code");
          });
        });
      }

      var techBody = document.getElementById("tech-roster-body");
      if (techBody) {
        techBody.innerHTML = techs.map(function (t) {
          return (
            "<tr>" +
            "<td><strong>" + esc(t.name) + '</strong><div class="form-hint mono">' + esc(t.id) + "</div></td>" +
            '<td><span class="badge badge-blue">' + esc(t.skill_level) + "</span></td>" +
            "<td><strong>" + esc(t.trust_score) + "</strong> / 100</td>" +
            "<td>FTR " + esc(t.first_time_right) + "% · Rating " + esc(t.rating) + "&#9733; · Parts " + esc(t.parts_compliance) + "%</td>" +
            "<td>" + (t.idfy_verified ? '<span class="badge badge-green">IDfy Verified</span>' : '<span class="badge badge-amber">Pending</span>') + "</td>" +
            "</tr>"
          );
        }).join("");
      }

      updateSelectedBanner();
    }

    function updateSelectedBanner() {
      var id = val("tech-request-select");
      var req = requestsCache.find(function (r) { return r.id === id; });
      var box = document.getElementById("selected-job-info");
      if (!box || !req) return;
      document.getElementById("gps-lat").value = req.society_lat;
      document.getElementById("gps-lon").value = req.society_lon;
      box.innerHTML =
        '<div class="alert">' +
        "<div><strong>" + esc(req.id) + "</strong> · " + esc(req.brand_name + " " + req.model) +
        " · Society: <strong>" + esc(req.society_name) + "</strong> (" + esc(req.society_lat + ", " + req.society_lon) + ")" +
        "<br/>Status: " + API.statusBadge(req.status) +
        " · Part Approved: <strong>" + (req.part_approved ? "Yes" : "No (Demo OTP: " + esc(req.part_approval_otp) + ")") + "</strong>" +
        " · Final Close OTP: <strong class=\"mono\">" + esc(req.final_otp) + "</strong>" +
        " · Telemetry Logs: <strong>" + req.telemetry.length + "</strong>" +
        " · Parts Scanned: <strong>" + req.parts_consumed.length + "</strong>" +
        "</div></div>";
    }

    var reqSelEl = document.getElementById("tech-request-select");
    if (reqSelEl) reqSelEl.addEventListener("change", updateSelectedBanner);

    var telForm = document.getElementById("telemetry-form");
    if (telForm) {
      telForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        var id = val("tech-request-select");
        try {
          await API.requestJSON("/api/requests/" + encodeURIComponent(id) + "/telemetry", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              suction_pressure: val("tel-suction"),
              discharge_pressure: val("tel-discharge"),
              voltage: val("tel-voltage"),
              current_amps: val("tel-current"),
              filter_restriction: val("tel-filter"),
              grille_delta_t: val("tel-delta"),
            }),
          });
          API.showToast("6-Point diagnostic telemetry logged!");
          await loadAll();
        } catch (err) {
          API.showToast(err.message);
        }
      });
    }

    var scanBtn = document.getElementById("scan-part-btn");
    if (scanBtn) {
      scanBtn.addEventListener("click", async function () {
        var id = val("tech-request-select");
        var code = val("scan-barcode-input");
        var fb = document.getElementById("scan-feedback");
        try {
          var res = await API.requestJSON("/api/requests/" + encodeURIComponent(id) + "/scan-part", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ barcode_datamatrix: code }),
          });
          fb.innerHTML = '<div class="alert success"><strong>Verified Genuine Part!</strong> ' + esc(res.part.part_name) + " · Warranty <strong>" + esc(res.warranty_id) + "</strong> active until " + esc(res.warranty_end) + "</div>";
          API.showToast("2D DataMatrix verified & warranty activated.");
          await loadAll();
        } catch (err) {
          fb.innerHTML = '<div class="alert error"><strong>Scan Rejected:</strong> ' + esc(err.message) + "</div>";
          API.showToast(err.message);
        }
      });
    }

    var farBtn = document.getElementById("gps-far-btn");
    if (farBtn) {
      farBtn.addEventListener("click", function () {
        var lat = parseFloat(val("gps-lat")) || 12.9562;
        document.getElementById("gps-lat").value = (lat + 0.0025).toFixed(6); // ~278m away
        API.showToast("Simulated technician GPS 278m away (outside 50m geofence).");
      });
    }
    var nearBtn = document.getElementById("gps-near-btn");
    if (nearBtn) {
      nearBtn.addEventListener("click", function () {
        updateSelectedBanner();
        API.showToast("Restored technician GPS inside 50m geofence.");
      });
    }

    var closeForm = document.getElementById("close-gate-form");
    if (closeForm) {
      closeForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        var id = val("tech-request-select");
        var fb = document.getElementById("close-feedback");
        try {
          var res = await API.requestJSON("/api/requests/" + encodeURIComponent(id) + "/close", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              tech_lat: parseFloat(val("gps-lat")),
              tech_lon: parseFloat(val("gps-lon")),
              thermal_grille_c: parseFloat(val("close-thermal")),
              final_otp: val("close-otp"),
              handshake: {
                old_part_photo: document.getElementById("chk-old-part").checked,
                barcode_scanned: document.getElementById("chk-barcode").checked,
                thermal_ok: document.getElementById("chk-thermal").checked,
                multimeter_ok: document.getElementById("chk-multimeter").checked,
              },
            }),
          });
          fb.innerHTML =
            '<div class="alert success"><strong>Job Verified &amp; Closed!</strong> Geofence: ' + esc(res.distance_m) +
            ' m · UPI Settled: <span class="mono">' + esc(res.upi_payment_ref) +
            '</span> · New Health Score: <strong>' + esc(res.new_health_score) +
            '</strong> · Updated DPP Hash: <span class="mono">' + esc(res.dpp_hash.slice(0, 16)) + "...</span></div>";
          API.showToast("Repair closed & appended to Digital Product Passport!");
          await loadAll();
        } catch (err) {
          fb.innerHTML = '<div class="alert error"><strong>Close Gate Blocked:</strong> ' + esc(err.message) + "</div>";
          API.showToast(err.message);
        }
      });
    }

    await loadAll();
  }

  /* ========================================================================
     5. Digital Product Passport & Lifecycle Hub (passport.html)
     ======================================================================== */
  async function initPassport() {
    var assets = await API.requestJSON("/api/assets");
    var sel = document.getElementById("dpp-asset-select");
    var view = document.getElementById("dpp-container");

    if (sel) {
      sel.innerHTML = assets.map(function (a) {
        return '<option value="' + esc(a.asset_uuid) + '">' + esc(a.brand_name + " " + a.model + " (" + a.serial_number + ") · " + a.owner_name) + "</option>";
      }).join("");
      var params = new URLSearchParams(window.location.search);
      var pre = params.get("uuid");
      if (pre) sel.value = pre;
    }

    async function renderAsset(uuid) {
      if (!uuid || !view) return;
      var a = await API.requestJSON("/api/assets/" + encodeURIComponent(uuid));
      var dpp = a.dpp_doc;
      var events = dpp.maintenance_genealogy || [];

      var eventsHtml = events.map(function (ev) {
        return (
          '<div class="timeline-item">' +
          '<div class="timeline-top"><strong>' + esc(ev.event_id + " · " + ev.job_type) + '</strong><span class="form-hint">' + esc(ev.timestamp) + "</span></div>" +
          "<p style=\"font-size:0.86rem;\">" + esc(ev.summary) + "</p>" +
          '<div class="form-hint" style="margin-top:0.3rem;">Req: ' + esc(ev.request_id || "—") + " · Tech: " + esc(ev.technician_id || "—") + " · Part SKU: " + esc(ev.part_sku || "—") + " · Warranty End: " + esc(ev.warranty_end || "—") + "</div>" +
          "</div>"
        );
      }).join("");

      var warrantyHtml = (a.warranties && a.warranties.length)
        ? a.warranties.map(function (w) {
            return '<div class="detail-item"><span>Warranty ' + esc(w.id) + " (" + esc(w.part_sku || "OEM Base") + ")</span><strong>" + API.statusBadge(w.status) + " · Until " + esc(w.end_date) + "</strong></div>";
          }).join("")
        : '<div class="detail-item"><span>Warranties</span><strong>No active part warranties yet</strong></div>';

      view.innerHTML =
        '<div class="passport-shell">' +
        '<div class="passport-banner">' +
        "<div>" +
        '<div style="font-size:0.78rem;opacity:0.85;text-transform:uppercase;letter-spacing:0.06em;">Persistent Digital Product Passport</div>' +
        '<h2 style="margin-top:0.15rem;">' + esc(a.brand_name + " " + a.model) + "</h2>" +
        '<div class="mono" style="font-size:0.82rem;opacity:0.9;">UUID: ' + esc(a.asset_uuid) + " · Serial: " + esc(a.serial_number) + "</div>" +
        "</div>" +
        '<div class="toolbar-group no-print">' +
        '<span class="badge badge-teal">Phase: ' + esc(a.lifecycle_phase) + "</span>" +
        '<button type="button" id="verify-hash-btn" class="btn btn-white btn-sm">Verify SHA-256 Hash</button>' +
        '<button type="button" onclick="window.print()" class="btn btn-outline-white btn-sm">Print DPP</button>' +
        "</div>" +
        "</div>" +
        '<div class="passport-body">' +
        '<div id="hash-verify-banner"></div>' +
        '<div class="detail-grid">' +
        '<div class="detail-item"><span>Owner (DPDP Status)</span><strong>' + esc(a.owner_name) + (a.owner_anonymized ? ' <span class="badge badge-dark">ERASED</span>' : "") + "</strong></div>" +
        '<div class="detail-item"><span>Society &amp; Grid Context</span><strong>' + esc(a.society_name) + " (" + esc(a.voltage_variance) + "% V-var)</strong></div>" +
        '<div class="detail-item"><span>Health Index &amp; Weibull Risk</span><strong>' + esc(a.health_score) + "/100 · " + esc(dpp.weibull_60day_risk_pct) + "% 60d risk</strong></div>" +
        '<div class="detail-item"><span>Est. Run Hours &amp; LEI</span><strong>' + esc(dpp.estimated_run_hours) + " hrs · LEI " + esc(dpp.lei_score) + "</strong></div>" +
        '<div class="detail-item"><span>Resale / Scrap Valuation</span><strong>&#8377;' + esc(dpp.resale_valuation_inr) + " / &#8377;" + esc(dpp.scrap_valuation_inr) + "</strong></div>" +
        '<div class="detail-item"><span>Tamper-Evidence Checksum</span><strong class="mono">' + esc(a.dpp_hash.slice(0, 24)) + "...</strong></div>" +
        "</div>" +
        '<div class="grid-2" style="margin-bottom:1.25rem;">' + warrantyHtml + "</div>" +
        '<div class="card-header" style="padding-left:0;padding-right:0;"><div class="card-title">Append-Only Maintenance Genealogy (' + events.length + ")</div></div>" +
        '<div class="timeline" style="margin-bottom:1.25rem;">' + eventsHtml + "</div>" +
        '<div class="card-header" style="padding-left:0;padding-right:0;"><div class="card-title">Raw JSONB DPP Document (PostgreSQL Mirror)</div></div>' +
        '<pre class="json-box">' + esc(JSON.stringify(dpp, null, 2)) + "</pre>" +
        '<div class="toolbar-group no-print" style="margin-top:1.25rem;">' +
        '<button type="button" class="btn btn-soft btn-sm lifecycle-btn" data-action="refurbish">Phase 7: Route to Refurbishment</button>' +
        '<button type="button" class="btn btn-primary btn-sm lifecycle-btn" data-action="resale">Phase 8: List on DPP Resale</button>' +
        '<button type="button" class="btn btn-secondary btn-sm lifecycle-btn" data-action="recycle">Phase 10: Certified CPCB Recycling</button>' +
        '<button type="button" id="dpdp-erase-btn" class="btn btn-danger btn-sm" data-user="' + esc(a.user_id) + '">DPDP Act: Erase Owner PII</button>' +
        "</div>" +
        "</div></div>";

      document.getElementById("verify-hash-btn").addEventListener("click", async function () {
        var res = await API.requestJSON("/api/assets/" + encodeURIComponent(a.asset_uuid) + "/verify-hash");
        document.getElementById("hash-verify-banner").innerHTML =
          '<div class="alert success"><strong>SHA-256 Integrity Verified:</strong> Stored &amp; recomputed checksums match (<span class="mono">' + esc(res.stored_hash) + "</span>).</div>";
        API.showToast("DPP checksum verified: tamper-free!");
      });

      view.querySelectorAll(".lifecycle-btn").forEach(function (btn) {
        btn.addEventListener("click", async function () {
          var action = btn.getAttribute("data-action");
          await API.requestJSON("/api/assets/" + encodeURIComponent(a.asset_uuid) + "/lifecycle", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action: action }),
          });
          API.showToast("Lifecycle phase updated: " + action);
          await renderAsset(a.asset_uuid);
          await loadResale();
        });
      });

      document.getElementById("dpdp-erase-btn").addEventListener("click", async function () {
        if (!confirm("Anonymize this owner's PII per DPDP Act 2023 while keeping anonymized failure curves?")) return;
        var uid = this.getAttribute("data-user");
        var res = await API.requestJSON("/api/privacy/erase", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ user_id: uid }),
        });
        API.showToast(res.message);
        await renderAsset(a.asset_uuid);
      });
    }

    async function loadResale() {
      var listings = await API.requestJSON("/api/resale");
      var el = document.getElementById("resale-listings-body");
      if (!el) return;
      el.innerHTML = listings.map(function (r) {
        return (
          "<tr>" +
          '<td class="mono"><strong>' + esc(r.id) + "</strong></td>" +
          "<td>" + esc(r.brand_name + " " + r.model) + '<div class="form-hint mono">' + esc(r.serial_number) + "</div></td>" +
          "<td>&#8377;" + esc(r.fair_value) + "</td>" +
          "<td>" + API.statusBadge("ACTIVE") + ' <span class="form-hint">' + esc(r.escrow_status) + "</span></td>" +
          '<td><a class="btn btn-soft btn-sm" href="passport.html?uuid=' + encodeURIComponent(r.asset_uuid) + '">Inspect DPP</a></td>' +
          "</tr>"
        );
      }).join("");
    }

    if (sel) {
      sel.addEventListener("change", function () { renderAsset(sel.value); });
      if (sel.value) await renderAsset(sel.value);
    }
    await loadResale();
  }

  document.addEventListener("DOMContentLoaded", function () {
    var page = document.body.getAttribute("data-page");
    if (page === "home") initHome();
    else if (page === "register") initRegister();
    else if (page === "diagnostics") initDiagnostics();
    else if (page === "technician") initTechnician();
    else if (page === "passport") initPassport();
  });
})(window);
