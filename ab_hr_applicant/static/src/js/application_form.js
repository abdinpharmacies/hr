odoo.define("ab_hr_applicant.application_form", [], function (require) {
  "use strict";

  console.log("✅ application_form.js loaded (odoo.define)");

  function byId(id) {
    return document.getElementById(id);
  }

  function clearRowInputs(row) {
    row.querySelectorAll("input, select, textarea").forEach((el) => {
      if (el.type === "checkbox" || el.type === "radio") el.checked = false;
      else el.value = "";
    });
  }

  async function loadCities(govId) {
    const city = byId("city_select");
    if (!city) return;

    city.innerHTML = '<option value="">Loading...</option>';

    try {
      const resp = await fetch(
        `/jobs/cities_http?governorate_id=${encodeURIComponent(govId)}`,
        { method: "GET" }
      );

      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);

      const data = await resp.json();

      city.innerHTML = '<option value="">Choose...</option>';
      (data || []).forEach((item) => {
        const opt = document.createElement("option");
        opt.value = item.id;
        opt.textContent = item.name;
        city.appendChild(opt);
      });
    } catch (e) {
      console.error("❌ loadCities error:", e);
      city.innerHTML = '<option value="">Error loading cities</option>';
    }
  }

  function cloneRow(container, rowSelector) {
    const first = container.querySelector(rowSelector);
    if (!first) return null;

    const row = first.cloneNode(true);
    clearRowInputs(row);
    container.appendChild(row);
    return row;
  }

  function init() {
    console.log("✅ init() running");

    // ===== Governorate -> City =====
    const gov = byId("gov_select");
    const city = byId("city_select");

    if (!gov || !city) {
      console.warn("⚠️ gov_select/city_select not found - check IDs in QWeb");
      return;
    }

    if (gov.value) loadCities(gov.value);

    gov.addEventListener("change", function () {
      const govId = gov.value;
      if (!govId) {
        city.innerHTML = '<option value="">Choose governorate first...</option>';
        return;
      }
      loadCities(govId);
    });

    // ===== Gender -> Military Status (Professional) =====
    const gender = byId("gender_select");
    const military = byId("military_status_select");

    if (gender && military) {
      function syncMilitary() {
        if (gender.value === "female") {
          military.value = "unrequired";
          military.disabled = true;
        } else {
          military.disabled = false;
        }
      }
      gender.addEventListener("change", syncMilitary);
      syncMilitary();
    }

    // ===== Add Experience =====
    const expBtn = byId("add_exp");
    const expContainer = byId("exp_container");

    if (expBtn && expContainer) {
      expBtn.addEventListener("click", function (e) {
        e.preventDefault();
        const row = cloneRow(expContainer, ".exp_row");
        if (!row) console.warn("⚠️ .exp_row not found in #exp_container");
      });
    }

    // ===== Add Course =====
    const courseBtn = byId("add_course");
    const courseContainer = byId("course_container");

    if (courseBtn && courseContainer) {
      courseBtn.addEventListener("click", function (e) {
        e.preventDefault();
        const row = cloneRow(courseContainer, ".course_row");
        if (!row) console.warn("⚠️ .course_row not found in #course_container");
      });
    }

    // ===== Remove Rows (delegated) =====
    document.body.addEventListener("click", function (e) {
      const btn = e.target.closest(".remove_row");
      if (!btn) return;

      e.preventDefault();

      const row = btn.closest(".row");
      if (!row) return;

      const expParent = row.closest("#exp_container");
      const courseParent = row.closest("#course_container");

      if (expParent) {
        const count = expParent.querySelectorAll(".exp_row").length;
        if (count <= 1) return;
        row.remove();
        return;
      }

      if (courseParent) {
        const count = courseParent.querySelectorAll(".course_row").length;
        if (count <= 1) return;
        row.remove();
      }
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
});
