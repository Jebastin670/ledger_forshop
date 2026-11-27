/*
 * Offline-friendly entry.
 *  - Keeps a copy of the customer list on the phone (IndexedDB) so search works offline.
 *  - If a bill/payment cannot be sent (no signal, slow network, timeout) it is saved
 *    on the phone and uploaded automatically later.
 *  - Every entry has a random client_id, so a retry never creates a duplicate.
 * Loaded on every page for logged-in users. Needs a reasonably modern phone browser.
 */
(function () {
  "use strict";

  var dbPromise = null;
  var syncing = false;
  var loginNeeded = false;

  /* ---------- tiny IndexedDB helpers ---------- */

  function openDB() {
    if (!window.indexedDB) return Promise.reject(new Error("IndexedDB not available"));
    if (!dbPromise) {
      dbPromise = new Promise(function (resolve, reject) {
        var request = indexedDB.open("shopledger", 1);
        request.onupgradeneeded = function () {
          var db = request.result;
          if (!db.objectStoreNames.contains("queue")) db.createObjectStore("queue", { keyPath: "client_id" });
          if (!db.objectStoreNames.contains("customers")) db.createObjectStore("customers", { keyPath: "id" });
        };
        request.onsuccess = function () { resolve(request.result); };
        request.onerror = function () { reject(request.error); };
      });
    }
    return dbPromise;
  }

  function asPromise(request) {
    return new Promise(function (resolve, reject) {
      request.onsuccess = function () { resolve(request.result); };
      request.onerror = function () { reject(request.error); };
    });
  }

  function store(name, mode) {
    return openDB().then(function (db) { return db.transaction(name, mode).objectStore(name); });
  }

  function queueAll() { return store("queue", "readonly").then(function (s) { return asPromise(s.getAll()); }); }
  function queuePut(item) { return store("queue", "readwrite").then(function (s) { return asPromise(s.put(item)); }); }
  function queueRemove(id) { return store("queue", "readwrite").then(function (s) { return asPromise(s.delete(id)); }); }
  function customersAll() { return store("customers", "readonly").then(function (s) { return asPromise(s.getAll()); }); }

  function customersReplace(list) {
    return openDB().then(function (db) {
      return new Promise(function (resolve, reject) {
        var tx = db.transaction("customers", "readwrite");
        var s = tx.objectStore("customers");
        s.clear();
        list.forEach(function (c) { s.put(c); });
        tx.oncomplete = function () { resolve(); };
        tx.onerror = function () { reject(tx.error); };
        tx.onabort = function () { reject(tx.error); };
      });
    });
  }

  /* ---------- customers (cached on the phone) ---------- */

  function refreshCustomers(url) {
    if (!navigator.onLine) return Promise.resolve(false);
    return fetch(url, { credentials: "same-origin", headers: { "Accept": "application/json" } })
      .then(function (r) {
        if ((r.headers.get("content-type") || "").indexOf("application/json") === -1) throw new Error("not json");
        return r.json();
      })
      .then(function (data) { return customersReplace(data.customers || []).then(function () { return true; }); })
      .catch(function () { return false; });
  }

  function searchCustomers(q) {
    var needle = q.toLowerCase();
    return customersAll().then(function (list) {
      return list.filter(function (c) {
        return c.name.toLowerCase().indexOf(needle) !== -1 || (c.phone || "").indexOf(needle) !== -1;
      }).sort(function (a, b) { return a.name.localeCompare(b.name); }).slice(0, 8);
    }).catch(function () { return []; });
  }

  function getCustomer(id) {
    return customersAll().then(function (list) {
      for (var i = 0; i < list.length; i++) if (String(list[i].id) === String(id)) return list[i];
      return null;
    }).catch(function () { return null; });
  }

  /* ---------- sending ---------- */

  function csrfToken() {
    var meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.content : "";
  }

  // Resolves to {network:true, login:bool} when it could not reach the server properly,
  // or {status, data} when the server answered with JSON.
  function send(item) {
    var fd = new FormData();
    Object.keys(item.fields).forEach(function (k) { fd.append(k, item.fields[k]); });
    fd.append("client_id", item.client_id);
    fd.append("entered_at", item.created_at);
    if (item.image) fd.append("image", item.image, item.imageName || "bill.jpg");

    var controller = window.AbortController ? new AbortController() : null;
    var timer = controller ? setTimeout(function () { controller.abort(); }, 25000) : null;

    return fetch(item.url, {
      method: "POST",
      body: fd,
      credentials: "same-origin",
      headers: { "X-CSRFToken": csrfToken(), "Accept": "application/json" },
      signal: controller ? controller.signal : undefined
    }).then(function (r) {
      if (timer) clearTimeout(timer);
      if ((r.headers.get("content-type") || "").indexOf("application/json") === -1) {
        return { network: true, login: r.status === 403 || r.redirected };
      }
      return r.json().then(function (data) { return { status: r.status, data: data }; });
    }).catch(function () {
      if (timer) clearTimeout(timer);
      return { network: true };
    });
  }

  function isOk(res) { return res.status === 200 || res.status === 201; }

  // Try now; if there is no connection, keep it on the phone.
  function submitEntry(item) {
    item.status = "waiting";
    var attempt = navigator.onLine ? send(item) : Promise.resolve({ network: true });
    return attempt.then(function (res) {
      if (!res.network && res.status !== 401) {
        if (isOk(res)) return { sent: true, data: res.data };
        return { error: true, errors: (res.data && res.data.errors) || ["Could not save."] };
      }
      if (res.status === 401 || res.login) loginNeeded = true;
      return queuePut(item).then(function () {
        updateStatus();
        return { queued: true };
      });
    }).catch(function () {
      return { error: true, errors: ["Could not save on this phone."] };
    });
  }

  function syncQueue() {
    if (syncing || !navigator.onLine) return Promise.resolve();
    syncing = true;
    return queueAll().then(function (items) {
      var waiting = items.filter(function (i) { return i.status !== "failed"; })
        .sort(function (a, b) { return a.created_at < b.created_at ? -1 : 1; });
      return waiting.reduce(function (chain, item) {
        return chain.then(function (stop) {
          if (stop) return true;
          return send(item).then(function (res) {
            if (res.network) { loginNeeded = !!res.login; return true; }      // try again later
            if (res.status === 401) { loginNeeded = true; return true; }
            if (isOk(res)) { loginNeeded = false; return queueRemove(item.client_id).then(function () { return false; }); }
            item.status = "failed";                                          // server refused it
            item.error = (res.data && res.data.errors ? res.data.errors.join(" ") : "Rejected");
            return queuePut(item).then(function () { return false; });
          });
        });
      }, Promise.resolve(false));
    }).catch(function () {}).then(function () {
      syncing = false;
      updateStatus();
      document.dispatchEvent(new CustomEvent("shop-queue-changed"));
    });
  }

  /* ---------- status bar + queue list ---------- */

  function renderQueue(items) {
    var list = document.getElementById("queue-list");
    var card = document.getElementById("queue-card");
    if (!list || !card) return;
    list.innerHTML = "";
    items.forEach(function (item) {
      var li = document.createElement("li");
      var text = document.createElement("span");
      text.textContent = item.label + (item.error ? " (" + item.error + ")" : "");
      li.appendChild(text);
      if (item.status === "failed") {
        var b = document.createElement("button");
        b.type = "button";
        b.className = "btn btn-small";
        b.textContent = card.dataset.discard || "Discard";
        b.addEventListener("click", function () { queueRemove(item.client_id).then(updateStatus); });
        li.appendChild(b);
      }
      list.appendChild(li);
    });
    card.hidden = items.length === 0;
  }

  function updateStatus() {
    var el = document.getElementById("sync-status");
    return queueAll().then(function (items) {
      renderQueue(items);
      if (!el) return;
      var waiting = items.filter(function (i) { return i.status !== "failed"; }).length;
      var failed = items.length - waiting;
      var parts = [];
      if (!navigator.onLine) parts.push(el.dataset.offline);
      if (waiting) parts.push(waiting + " " + el.dataset.waiting);
      if (failed) parts.push(failed + " " + el.dataset.failed);
      if (loginNeeded && waiting) parts.push(el.dataset.login);
      el.textContent = parts.join(" \u00B7 ");
      el.hidden = parts.length === 0;
      el.classList.toggle("sync-bad", failed > 0 || loginNeeded || !navigator.onLine);
    }).catch(function () {});
  }

  window.addEventListener("online", function () { updateStatus(); syncQueue(); });
  window.addEventListener("offline", updateStatus);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) syncQueue(); });
  setInterval(syncQueue, 60000);

  window.ShopOffline = {
    refreshCustomers: refreshCustomers,
    searchCustomers: searchCustomers,
    getCustomer: getCustomer,
    submitEntry: submitEntry,
    syncQueue: syncQueue,
    updateStatus: updateStatus
  };

  updateStatus();
  syncQueue();

  // Lets the counter pages open with no connection (browsers allow this only on HTTPS or localhost).
  if ("serviceWorker" in navigator && document.body.dataset.swUrl) {
    navigator.serviceWorker.register(document.body.dataset.swUrl).catch(function () {});
  }
})();