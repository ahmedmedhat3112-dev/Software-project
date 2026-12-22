/* In-app notification bell (FR-08).
   Polls /notifications every 30 s. If the user allowed browser notifications,
   new items also appear as desktop notifications. */
(function () {
    "use strict";

    var root = document.getElementById("notif-root");
    if (!root) return;

    var POLL_MS = 30000;
    var lastSeenId = null;
    var open = false;

    root.style.position = "relative";
    root.style.display = "inline-block";

    var button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-sm btn-outline-secondary";
    button.setAttribute("aria-label", "Notifications");
    button.textContent = "🔔 ";

    var badge = document.createElement("span");
    badge.className = "badge bg-danger";
    badge.style.display = "none";
    button.appendChild(badge);

    var panel = document.createElement("div");
    panel.style.cssText =
        "display:none;position:absolute;right:0;top:110%;width:320px;max-height:360px;" +
        "overflow:auto;background:#fff;color:#212529;border:1px solid #dee2e6;" +
        "border-radius:8px;box-shadow:0 6px 20px rgba(0,0,0,.15);z-index:1050;text-align:left";

    root.appendChild(button);
    root.appendChild(panel);

    function render(data) {
        var unread = data.unread || 0;
        badge.textContent = unread;
        badge.style.display = unread > 0 ? "inline-block" : "none";

        panel.textContent = "";

        if (!data.items.length) {
            var empty = document.createElement("div");
            empty.style.padding = "12px";
            empty.textContent = "No notifications yet.";
            panel.appendChild(empty);
            return;
        }

        data.items.forEach(function (item) {
            var row = document.createElement(item.link ? "a" : "div");
            if (item.link) row.href = item.link;
            row.style.cssText =
                "display:block;padding:10px 12px;border-bottom:1px solid #eee;" +
                "color:inherit;text-decoration:none;" +
                (item.is_read ? "" : "background:#eef5ff;font-weight:600;");

            var text = document.createElement("div");
            text.textContent = item.message;

            var time = document.createElement("small");
            time.style.color = "#6c757d";
            time.textContent = item.created_at;

            row.appendChild(text);
            row.appendChild(time);
            panel.appendChild(row);
        });
    }

    function desktopNotify(items) {
        if (!("Notification" in window) || Notification.permission !== "granted") return;

        items.forEach(function (item) {
            if (!item.is_read && (lastSeenId === null || item.id > lastSeenId)) {
                new Notification("TaskHarbor", { body: item.message });
            }
        });
    }

    function load() {
        fetch("/notifications", { credentials: "same-origin" })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (data) {
                if (!data) return;

                if (lastSeenId !== null) desktopNotify(data.items);

                if (data.items.length) {
                    var newest = data.items[0].id;
                    if (lastSeenId === null || newest > lastSeenId) lastSeenId = newest;
                } else if (lastSeenId === null) {
                    lastSeenId = 0;
                }

                render(data);
            })
            .catch(function () { /* offline: try again on the next tick */ });
    }

    button.addEventListener("click", function () {
        open = !open;
        panel.style.display = open ? "block" : "none";

        if (open) {
            if ("Notification" in window && Notification.permission === "default") {
                Notification.requestPermission();
            }

            fetch("/notifications/read", { method: "POST", credentials: "same-origin" })
                .then(function () {
                    badge.style.display = "none";
                });
        }
    });

    document.addEventListener("click", function (event) {
        if (open && !root.contains(event.target)) {
            open = false;
            panel.style.display = "none";
            load();
        }
    });

    load();
    setInterval(load, POLL_MS);
})();
