/*
 * Counter pages (new bill / receive payment).
 * Customer search runs on the phone's own copy of the customer list, so it is instant
 * and works offline. Saving goes through ShopOffline.submitEntry (send now, or queue).
 */
(function () {
  "use strict";

  var form = document.getElementById("entry-form");
  if (!form || !window.ShopOffline) return;

  var S = window.ShopOffline;
  var d = form.dataset;
  var kind = d.kind;                                   // "bill" or "payment"

  var input = document.getElementById("customer-input");
  var results = document.getElementById("customer-results");
  var chip = document.getElementById("customer-chip");
  var amount = document.getElementById("amount");
  var note = document.getElementById("note");
  var buyerRow = document.getElementById("buyer-row");
  var buyer = document.getElementById("buyer");
  var photo = document.getElementById("photo");
  var preview = document.getElementById("photo-preview");
  var button = document.getElementById("save-btn");
  var message = document.getElementById("result-msg");
  var chosen = null;

  function rupees(v) {
    return "\u20B9" + Number(v).toLocaleString("en-IN", { maximumFractionDigits: 2 });
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;     // textContent: names can never inject HTML
    return node;
  }

  function show(text, type) {
    message.hidden = false;
    message.className = "alert alert-" + type;
    message.textContent = text;
  }

  function radioValue(name) {
    var r = form.querySelector('input[name="' + name + '"]:checked');
    return r ? r.value : "";
  }

  function newId() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return "c" + Date.now().toString(36) + Math.random().toString(36).slice(2, 12);
  }

  /* ----- customer picker ----- */

  function updateBuyerRow() {
    if (!buyerRow) return;
    buyerRow.hidden = !(chosen && chosen.is_walkin_book && radioValue("payment_type") === "credit");
  }

  function pick(c) {
    chosen = c;
    results.innerHTML = "";
    input.hidden = true;
    chip.hidden = false;
    chip.innerHTML = "";
    chip.appendChild(el("strong", "", c.name));
    chip.appendChild(el("span", Number(c.balance) > 0 ? "amount-due" : "muted", " " + d.msgBalance + " " + rupees(c.balance)));
    if (c.over_limit) chip.appendChild(el("span", "tag tag-over", d.msgOver));
    var clear = el("button", "link-btn", "\u2715");
    clear.type = "button";
    clear.addEventListener("click", clearPick);
    chip.appendChild(clear);
    updateBuyerRow();
  }

  function clearPick() {
    chosen = null;
    chip.hidden = true;
    input.hidden = false;
    input.value = "";
    updateBuyerRow();
  }

  function renderResults(list) {
    results.innerHTML = "";
    list.forEach(function (c) {
      var li = document.createElement("li");
      var b = el("button", "pick-btn");
      b.type = "button";
      b.appendChild(el("span", "", c.name));
      if (c.phone) b.appendChild(el("small", "muted", c.phone));
      b.addEventListener("click", function () { pick(c); });
      li.appendChild(b);
      li.appendChild(el("strong", Number(c.balance) > 0 ? "amount-due" : "", rupees(c.balance)));
      results.appendChild(li);
    });
  }

  input.addEventListener("input", function () {
    var q = input.value.trim();
    if (q.length < 2) { results.innerHTML = ""; return; }
    S.searchCustomers(q).then(renderResults);
  });

  Array.prototype.forEach.call(form.querySelectorAll('input[name="payment_type"]'), function (r) {
    r.addEventListener("change", updateBuyerRow);
  });

  function preselect() {
    var id = new URLSearchParams(window.location.search).get("customer");
    if (id && !chosen) S.getCustomer(id).then(function (c) { if (c && !chosen) pick(c); });
  }

  preselect();                                          // from the phone's copy, even offline
  S.refreshCustomers(d.customersUrl).then(preselect);

  /* ----- photo: preview and shrink before upload (saves data on a weak connection) ----- */

  if (photo) {
    photo.addEventListener("change", function () {
      var file = photo.files[0];
      if (!file) { preview.hidden = true; return; }
      preview.src = URL.createObjectURL(file);
      preview.hidden = false;
    });
  }

  function shrink(file) {
    return new Promise(function (resolve) {
      if (!file || file.size < 400 * 1024 || !window.HTMLCanvasElement) { resolve(file); return; }
      var img = new Image();
      var url = URL.createObjectURL(file);
      img.onload = function () {
        var scale = Math.min(1, 1600 / Math.max(img.width, img.height));
        var canvas = document.createElement("canvas");
        canvas.width = Math.round(img.width * scale);
        canvas.height = Math.round(img.height * scale);
        canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
        URL.revokeObjectURL(url);
        canvas.toBlob(function (blob) { resolve(blob && blob.size < file.size ? blob : file); }, "image/jpeg", 0.8);
      };
      img.onerror = function () { URL.revokeObjectURL(url); resolve(file); };
      img.src = url;
    });
  }

  /* ----- save ----- */

  function validate() {
    var value = parseFloat(amount.value);
    if (!(value > 0)) return d.msgAmount;
    if (kind === "payment" && !chosen) return d.msgPick;
    if (kind === "bill") {
      var credit = radioValue("payment_type") === "credit";
      if (credit && !chosen) return d.msgPick;
      if (credit && chosen.is_walkin_book && !buyer.value.trim()) return d.msgBuyer;
    }
    return "";
  }

  function resetForm() {
    clearPick();
    amount.value = "";
    note.value = "";
    if (buyer) buyer.value = "";
    if (photo) { photo.value = ""; preview.hidden = true; }
    amount.focus();
  }

  form.addEventListener("submit", function (ev) {
    ev.preventDefault();
    var problem = validate();
    if (problem) { show(problem, "error"); return; }

    button.disabled = true;
    var file = (kind === "bill" && photo && photo.files[0]) ? photo.files[0] : null;

    shrink(file).then(function (blob) {
      var fields = { customer: chosen ? chosen.id : "", amount: amount.value, note: note.value.trim() };
      if (kind === "bill") {
        fields.payment_type = radioValue("payment_type");
        fields.buyer_name = buyer ? buyer.value.trim() : "";
      } else {
        fields.mode = radioValue("mode");
      }
      return S.submitEntry({
        client_id: newId(),
        kind: kind,
        url: d.postUrl,
        fields: fields,
        image: blob || null,
        imageName: "bill.jpg",
        created_at: new Date().toISOString(),
        label: (chosen ? chosen.name : "Cash") + " " + rupees(amount.value) + (kind === "payment" ? " (payment)" : "")
      });
    }).then(function (result) {
      if (result.sent) {
        var text = d.msgSaved + " #" + result.data.id + ". " + result.data.customer + ": " +
                   d.msgBalance + " " + rupees(result.data.balance);
        if (result.data.warning) text += " " + result.data.warning;
        show(text, result.data.warning ? "warning" : "success");
        resetForm();
        S.refreshCustomers(d.customersUrl);
      } else if (result.queued) {
        show(d.msgQueued, "warning");
        resetForm();
      } else {
        show((result.errors || ["Could not save."]).join(" "), "error");
      }
    }).catch(function () {
      show("Could not save.", "error");
    }).then(function () {
      button.disabled = false;
    });
  });

  document.addEventListener("shop-queue-changed", function () { S.refreshCustomers(d.customersUrl); });
})();