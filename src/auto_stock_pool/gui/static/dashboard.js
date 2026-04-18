(function () {
  function pretty(payload) {
    try {
      return JSON.stringify(payload, null, 2);
    } catch (error) {
      return String(payload);
    }
  }

  async function submitForm(event) {
    const form = event.currentTarget;
    event.preventDefault();
    const url = form.dataset.apiPost;
    if (!url) {
      return;
    }
    const resultNode = form.querySelector(".js-form-result") || form.parentElement.querySelector(".js-form-result");
    const formData = new FormData(form);
    try {
      const response = await fetch(url, {
        method: "POST",
        headers: {
          "Accept": "application/json",
          "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
        },
        body: new URLSearchParams(formData),
      });
      const payload = await response.json();
      if (resultNode) {
        resultNode.textContent = pretty(payload);
        resultNode.classList.toggle("is-error", !response.ok || payload.ok === false);
      }
      if (response.ok) {
        window.setTimeout(function () {
          window.location.reload();
        }, 700);
      }
    } catch (error) {
      if (resultNode) {
        resultNode.textContent = String(error);
        resultNode.classList.add("is-error");
      }
    }
  }

  async function pollRefresh() {
    const body = document.body;
    const apiPath = body.dataset.autoRefreshApi;
    const refreshToken = body.dataset.refreshToken;
    if (!apiPath) {
      return;
    }
    const url = new URL(apiPath, window.location.origin);
    url.search = window.location.search;
    try {
      const response = await fetch(url.toString(), { headers: { "Accept": "application/json" } });
      if (!response.ok) {
        return;
      }
      const payload = await response.json();
      if (payload.refresh_token && payload.refresh_token !== refreshToken) {
        window.location.reload();
      }
    } catch (error) {
      console.debug("refresh poll failed", error);
    }
  }

  async function pollMonitor() {
    const url = document.body.dataset.monitorStatusUrl;
    if (!url) {
      return;
    }
    try {
      const response = await fetch(url, { headers: { "Accept": "application/json" } });
      if (!response.ok) {
        return;
      }
      const payload = await response.json();
      document.querySelectorAll("[data-monitor-field]").forEach(function (node) {
        const field = node.dataset.monitorField;
        node.textContent = payload[field] || "-";
      });
    } catch (error) {
      console.debug("monitor poll failed", error);
    }
  }

  document.querySelectorAll("form[data-api-post]").forEach(function (form) {
    form.addEventListener("submit", submitForm);
  });

  window.setInterval(function () {
    pollRefresh();
    pollMonitor();
  }, 15000);
})();
