(function () {
  "use strict";

  var app = document.getElementById("app");
  var mobileNav = document.getElementById("mobileNav");
  var mobileNavScrim = document.getElementById("mobileNavScrim");
  var mobileMenu = document.getElementById("mobileMenu");
  var screens = document.querySelectorAll(".screen");
  var links = document.querySelectorAll("[data-screen-link]");

  function setMobileNav(open) {
    if (!mobileNav) return;
    mobileNav.classList.toggle("is-open", open);
    if (mobileNavScrim) mobileNavScrim.hidden = !open;
    if (mobileMenu) {
      mobileMenu.setAttribute("aria-expanded", open ? "true" : "false");
      mobileMenu.setAttribute("aria-label", open ? "Close menu" : "Open menu");
      var use = mobileMenu.querySelector("use");
      if (use) use.setAttribute("href", open ? "#i-x" : "#i-menu");
    }
  }

  function showScreen(name, updateHash) {
    if (!name) name = "monitor";
    screens.forEach(function (screen) {
      screen.classList.toggle("is-active", screen.dataset.screen === name);
    });
    links.forEach(function (link) {
      link.classList.toggle("is-active", link.dataset.screenLink === name);
    });
    app.classList.toggle("is-login", name === "login");
    setMobileNav(false);
    if (updateHash !== false) history.replaceState(null, "", "#" + name);
    window.scrollTo(0, 0);
  }

  links.forEach(function (link) {
    link.addEventListener("click", function (event) {
      event.preventDefault();
      showScreen(link.dataset.screenLink);
    });
  });

  var initial = location.hash.replace("#", "");
  if (initial) showScreen(initial, false);

  /* clock */
  function tick() {
    var time = new Date().toLocaleTimeString("en-GB", { hour12: false });
    document.querySelectorAll("[data-clock]").forEach(function (el) {
      el.textContent = time;
    });
  }
  tick();
  setInterval(tick, 1000);

  /* mobile menu */
  if (mobileMenu) {
    mobileMenu.addEventListener("click", function () {
      setMobileNav(!mobileNav.classList.contains("is-open"));
    });
  }
  if (mobileNavScrim) {
    mobileNavScrim.addEventListener("click", function () {
      setMobileNav(false);
    });
  }
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") setMobileNav(false);
  });

  /* recognition mode */
  function setMode(mode) {
    document.querySelectorAll("[data-mode-group] button").forEach(function (button) {
      button.classList.toggle("is-active", button.dataset.mode === mode);
    });
    document.querySelectorAll("[data-mode-card]").forEach(function (card) {
      var active = card.dataset.modeCard === mode;
      card.classList.toggle("is-active", active);
      var chip = card.querySelector(".chip");
      if (active && !chip) {
        var span = document.createElement("span");
        span.className = "chip chip-accent";
        span.textContent = "Active";
        card.appendChild(span);
      } else if (!active && chip) {
        chip.remove();
      }
    });
    document.querySelectorAll("[data-mode-label]").forEach(function (el) {
      el.textContent = mode.charAt(0).toUpperCase() + mode.slice(1);
    });
  }
  document.querySelectorAll("[data-mode-group] button").forEach(function (button) {
    button.addEventListener("click", function () {
      setMode(button.dataset.mode);
    });
  });
  document.querySelectorAll("[data-mode-card]").forEach(function (card) {
    card.addEventListener("click", function () {
      setMode(card.dataset.modeCard);
    });
  });

  /* voice */
  var voiceButton = document.querySelector("[data-voice-toggle]");
  if (voiceButton) {
    voiceButton.addEventListener("click", function () {
      var on = voiceButton.getAttribute("aria-pressed") !== "false";
      var next = !on;
      voiceButton.setAttribute("aria-pressed", String(next));
      var label = voiceButton.querySelector("[data-voice-label]");
      if (label) label.textContent = next ? "Voice on" : "Voice off";
      var use = voiceButton.querySelector("use");
      if (use) use.setAttribute("href", next ? "#i-volume" : "#i-volume-x");
    });
  }

  /* camera standby */
  var video = document.getElementById("videoStage");
  document.querySelectorAll("[data-camera-toggle]").forEach(function (button) {
    button.addEventListener("click", function () {
      var off = video.classList.toggle("is-off");
      document.querySelectorAll("[data-cam-label]").forEach(function (label) {
        label.textContent = off ? "Camera off" : "Camera on";
      });
    });
  });

  /* filter chips */
  document.querySelectorAll("[data-chip-group]").forEach(function (group) {
    group.querySelectorAll(".chip-filter").forEach(function (chip) {
      chip.addEventListener("click", function () {
        group.querySelectorAll(".chip-filter").forEach(function (item) {
          item.classList.toggle("is-active", item === chip);
        });
      });
    });
  });

  /* chart range */
  document.querySelectorAll(".chart-range").forEach(function (group) {
    group.querySelectorAll("button").forEach(function (button) {
      button.addEventListener("click", function () {
        group.querySelectorAll("button").forEach(function (item) {
          item.classList.toggle("is-active", item === button);
        });
      });
    });
  });

  /* person sheet */
  var sheet = document.getElementById("personSheet");
  var captureGrid = document.getElementById("captureGrid");

  function openSheet(row) {
    var captures = Number(row.dataset.captures || 5);
    document.getElementById("sheetInitials").textContent = row.dataset.initials;
    document.getElementById("sheetName").textContent = row.dataset.name;
    document.getElementById("sheetId").textContent = row.dataset.id;
    document.getElementById("sheetRole").textContent = row.dataset.role;
    document.getElementById("sheetRowId").textContent = row.dataset.id;
    document.getElementById("sheetRowRole").textContent = row.dataset.role;
    document.getElementById("sheetCaptureChip").textContent = captures + " / 5";
    document.getElementById("sheetCaptures").textContent = captures + " of 5 captures";
    document.getElementById("sheetProgress").style.width = (captures / 5) * 100 + "%";
    Array.prototype.forEach.call(captureGrid.children, function (el, index) {
      el.classList.toggle("is-empty", index >= captures);
    });
    document.body.classList.add("sheet-open");
    sheet.setAttribute("aria-hidden", "false");
  }

  function closeSheet() {
    document.body.classList.remove("sheet-open");
    sheet.setAttribute("aria-hidden", "true");
  }

  document.querySelectorAll("[data-person-row]").forEach(function (row) {
    row.addEventListener("click", function () {
      openSheet(row);
    });
  });
  document.querySelectorAll("[data-sheet-close]").forEach(function (el) {
    el.addEventListener("click", closeSheet);
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") closeSheet();
  });

  /* activity detail rows */
  function meter(value, cls) {
    if (!value || value === "—") return "";
    return (
      '<div class="meter-sm ' +
      (cls || "") +
      '"><i style="width:' +
      Math.round(Number(value) * 100) +
      '%"></i></div>'
    );
  }

  document.querySelectorAll(".log-row[data-expand]").forEach(function (row) {
    row.addEventListener("click", function () {
      var next = row.nextElementSibling;
      if (next && next.classList.contains("detail-row")) {
        var open = next.classList.toggle("is-open");
        row.classList.toggle("is-open", open);
        return;
      }
      var tr = document.createElement("tr");
      tr.className = "detail-row is-open";
      tr.innerHTML =
        '<td colspan="8"><div class="detail-grid">' +
        "<div><span>Cosine score</span><strong>" +
        row.dataset.score +
        "</strong>" +
        meter(row.dataset.score) +
        "</div>" +
        "<div><span>Margin</span><strong>" +
        row.dataset.margin +
        "</strong>" +
        meter(row.dataset.margin) +
        "</div>" +
        "<div><span>Liveness</span><strong>" +
        row.dataset.liveness +
        "</strong>" +
        meter(row.dataset.liveness, "success") +
        "</div>" +
        '<div class="detail-note"><span>Decision trace</span><p>' +
        row.dataset.note +
        "</p></div>" +
        "</div></td>";
      row.after(tr);
      row.classList.add("is-open");
    });
  });

  /* sliders */
  document.querySelectorAll('input[type="range"]').forEach(function (range) {
    var out = document.querySelector('[data-range-out="' + range.id + '"]');
    function update() {
      var min = Number(range.min);
      var max = Number(range.max);
      var pct = ((Number(range.value) - min) / (max - min)) * 100;
      range.style.setProperty("--fill", pct + "%");
      if (out) out.value = Number(range.value).toFixed(2);
    }
    range.addEventListener("input", update);
    update();
  });

  /* password visibility */
  var password = document.getElementById("password");
  var passwordToggle = document.getElementById("pwToggle");
  if (passwordToggle) {
    passwordToggle.addEventListener("click", function () {
      var visible = password.type === "text";
      password.type = visible ? "password" : "text";
      passwordToggle.setAttribute("aria-label", visible ? "Show password" : "Hide password");
      var use = passwordToggle.querySelector("use");
      if (use) use.setAttribute("href", visible ? "#i-eye" : "#i-eye-off");
    });
  }

  /* settings section nav */
  var settingsLinks = document.querySelectorAll(".settings-nav a");
  settingsLinks.forEach(function (link) {
    link.addEventListener("click", function () {
      settingsLinks.forEach(function (item) {
        item.classList.toggle("is-active", item === link);
      });
    });
  });

  /* preview form does not submit */
  var loginForm = document.getElementById("loginForm");
  if (loginForm) {
    loginForm.addEventListener("submit", function (event) {
      event.preventDefault();
    });
  }

  /* deep links used for review screenshots */
  var params = new URLSearchParams(location.search);
  if (params.get("sheet") === "1") {
    var firstPerson = document.querySelector("[data-person-row]");
    if (firstPerson) openSheet(firstPerson);
  }
  if (params.get("expand") === "1") {
    var firstLog = document.querySelector(".log-row[data-expand]");
    if (firstLog) firstLog.click();
  }
  if (params.get("menu") === "1" && mobileMenu) {
    mobileMenu.click();
  }
  if (params.get("off") === "1") {
    var camToggle = document.querySelector("[data-camera-toggle]");
    if (camToggle) camToggle.click();
  }
})();
