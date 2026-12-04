/**
 * Kinetic OS – REST API Client & Shared UI Helpers
 */
(function (global) {
  "use strict";

  async function requestJSON(url, options) {
    var res = await fetch(url, options || {});
    var data = await res.json().catch(function () { return {}; });
    if (!res.ok) {
      var err = new Error(data.error || "Request failed (" + res.status + ")");
      err.status = res.status;
      err.payload = data;
      throw err;
    }
    return data;
  }

  function esc(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showToast(msg) {
    var toast = document.getElementById("kos-toast");
    if (!toast) {
      toast = document.createElement("div");
      toast.id = "kos-toast";
      toast.className = "toast";
      document.body.appendChild(toast);
    }
    toast.textContent = msg;
    toast.classList.add("show");
    clearTimeout(toast._timer);
    toast._timer = setTimeout(function () {
      toast.classList.remove("show");
    }, 3400);
  }

  function statusBadge(status) {
    var map = {
      CREATED: "badge-neutral",
      DIAGNOSED: "badge-blue",
      ASSIGNED: "badge-amber",
      IN_PROGRESS: "badge-blue",
      COMPLETED: "badge-green",
      ACTIVE: "badge-green",
      EXPIRED: "badge-red",
    };
    return '<span class="badge ' + (map[status] || "badge-neutral") + '">' + esc(status) + "</span>";
  }

  function gateBadge(tier) {
    if (!tier) return '<span class="badge badge-neutral">PENDING AI</span>';
    if (tier === "HIGH DETERMINISM") return '<span class="badge badge-teal">HIGH DETERMINISM (&ge;85%)</span>';
    if (tier === "PROBABILISTIC") return '<span class="badge badge-amber">PROBABILISTIC (50-84%)</span>';
    return '<span class="badge badge-dark">INDETERMINATE (&lt;50% · L3)</span>';
  }

  function leiBadge(decision, score) {
    if (!decision) return '<span class="badge badge-neutral">Pending</span>';
    var cls = decision === "REPAIR" ? "badge-green" : decision === "CONDITIONAL_REPAIR" ? "badge-amber" : "badge-red";
    return '<span class="badge ' + cls + '">LEI ' + esc(score) + " · " + esc(decision) + "</span>";
  }

  function initChrome() {
    var toggle = document.getElementById("nav-toggle");
    var links = document.getElementById("nav-links");
    if (toggle && links) {
      toggle.addEventListener("click", function () {
        links.classList.toggle("open");
      });
    }

    var resetBtn = document.getElementById("reset-db-btn");
    if (resetBtn) {
      resetBtn.addEventListener("click", async function () {
        if (!confirm("Reset the Kinetic OS SQLite database to the original exhibition seed data?")) return;
        try {
          await requestJSON("/api/admin/reset", { method: "POST" });
          showToast("SQLite database reset to exhibition seed data.");
          setTimeout(function () { window.location.reload(); }, 450);
        } catch (err) {
          showToast(err.message);
        }
      });
    }
  }

  document.addEventListener("DOMContentLoaded", initChrome);

  global.KineticAPI = {
    requestJSON: requestJSON,
    esc: esc,
    showToast: showToast,
    statusBadge: statusBadge,
    gateBadge: gateBadge,
    leiBadge: leiBadge,
  };
})(window);
