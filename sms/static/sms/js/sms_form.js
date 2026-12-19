/* ==========================================================================
   SMS Form Progressive Enhancement (Member 2)
   - Live character counter & SMS segment estimation
   - Live message preview (XSS-safe textContent)
   - Non-blocking phone format usability hint (server validation is authoritative)
   - Clear Form reset & Send SMS loading indicator
   - Dismissible notification banners
   ========================================================================== */

(function () {
  "use strict";

  const MAX_LENGTH = 1600;
  const E164_REGEX = /^\+[1-9]\d{7,14}$/;
  const SEPARATORS_REGEX = /[\s\-().]+/g;

  const form = document.getElementById("sms-compose-form");
  const recipientInput = document.getElementById("id_recipient");
  const bodyInput = document.getElementById("id_body");
  const recipientStatus = document.getElementById("recipient-status");
  const bodyCounter = document.getElementById("body-counter");
  const previewRecipient = document.getElementById("preview-recipient");
  const previewBubble = document.getElementById("preview-bubble");
  const previewSegments = document.getElementById("preview-segments");
  const sendBtn = document.getElementById("send-sms-btn");
  const clearBtn = document.getElementById("clear-form-btn");

  function computeSegments(length) {
    if (length === 0) return 0;
    if (length <= 160) return 1;
    return Math.ceil(length / 153);
  }

  function updateRecipientHint() {
    if (!recipientInput) return;
    const raw = recipientInput.value.trim();
    const normalized = raw.replace(SEPARATORS_REGEX, "");

    if (previewRecipient) {
      previewRecipient.textContent = raw || "+639171234567";
    }

    if (!recipientStatus) return;
    recipientStatus.classList.remove("field-badge-valid", "field-badge-hint");

    if (!raw) {
      recipientStatus.textContent = "";
      return;
    }

    if (E164_REGEX.test(normalized)) {
      recipientStatus.textContent = "Valid E.164 format";
      recipientStatus.classList.add("field-badge-valid");
    } else if (!normalized.startsWith("+")) {
      recipientStatus.textContent = "Start with '+' and country code";
      recipientStatus.classList.add("field-badge-hint");
    } else {
      recipientStatus.textContent = "Use 8-15 digits after '+'";
      recipientStatus.classList.add("field-badge-hint");
    }
  }

  function updateMessageState() {
    if (!bodyInput) return;
    const text = bodyInput.value;
    const length = text.length;
    const segments = computeSegments(length);
    const segmentLabel = segments === 1 ? "segment" : "segments";

    if (bodyCounter) {
      bodyCounter.textContent =
        length.toLocaleString() +
        " / " +
        MAX_LENGTH.toLocaleString() +
        " chars · " +
        (segments || 1) +
        " " +
        (segments <= 1 ? "segment" : "segments");

      bodyCounter.classList.remove("char-counter-warn", "char-counter-limit");
      if (length >= MAX_LENGTH) {
        bodyCounter.classList.add("char-counter-limit");
      } else if (length > 160) {
        bodyCounter.classList.add("char-counter-warn");
      }
    }

    if (previewBubble) {
      if (text.trim().length > 0) {
        previewBubble.textContent = text;
        previewBubble.classList.remove("sms-bubble-empty");
      } else {
        previewBubble.textContent =
          "Your message preview will appear here as you type...";
        previewBubble.classList.add("sms-bubble-empty");
      }
    }

    if (previewSegments) {
      previewSegments.textContent =
        length.toLocaleString() +
        " " +
        (length === 1 ? "character" : "characters") +
        " · " +
        segments +
        " " +
        segmentLabel;
    }
  }

  if (recipientInput) {
    recipientInput.addEventListener("input", updateRecipientHint);
    updateRecipientHint();
  }

  if (bodyInput) {
    bodyInput.addEventListener("input", updateMessageState);
    updateMessageState();
  }

  if (clearBtn && form) {
    clearBtn.addEventListener("click", function () {
      if (recipientInput) {
        recipientInput.value = "";
        recipientInput.classList.remove("is-invalid");
        recipientInput.removeAttribute("aria-invalid");
      }
      if (bodyInput) {
        bodyInput.value = "";
        bodyInput.classList.remove("is-invalid");
        bodyInput.removeAttribute("aria-invalid");
      }
      form.querySelectorAll(".field-errors, .form-nonfield-errors").forEach(function (el) {
        el.remove();
      });
      updateRecipientHint();
      updateMessageState();
      if (recipientInput) {
        recipientInput.focus();
      }
    });
  }

  if (form && sendBtn) {
    form.addEventListener("submit", function () {
      sendBtn.disabled = true;
      sendBtn.classList.add("is-loading");
      const label = sendBtn.querySelector(".btn-label");
      if (label) {
        label.textContent = "Sending...";
      }
    });
  }

  document.querySelectorAll("[data-dismiss-alert]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const alertEl = btn.closest(".alert");
      if (alertEl) {
        alertEl.remove();
      }
    });
  });
})();
