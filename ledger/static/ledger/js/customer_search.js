/*
 * Fast customer search: starts after 2 characters, waits 250ms after typing stops.
 * Needs: <input id="customer-search" data-url="..."> and <ul id="customer-results">.
 * The counter page can reuse this later (listen for the "customer-picked" event).
 */
(function () {
  var input = document.getElementById("customer-search");
  var list = document.getElementById("customer-results");
  var hint = document.getElementById("search-hint");
  if (!input || !list) return;

  var url = input.dataset.url;
  var timer = null;

  function rupees(value) {
    return "\u20B9" + Number(value).toLocaleString("en-IN", { maximumFractionDigits: 2 });
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;   // textContent: safe against HTML in names
    return node;
  }

  function render(results) {
    list.innerHTML = "";
    if (!results.length) {
      list.appendChild(el("li", "empty", "No customer found."));
      return;
    }
    results.forEach(function (c) {
      var li = document.createElement("li");

      var link = el("a", "result-link");
      link.href = c.url;
      link.appendChild(el("span", "", c.name));
      if (c.is_walkin_book) link.appendChild(el("span", "tag", "walk-in book"));
      if (c.over_limit) link.appendChild(el("span", "tag tag-over", "over limit"));
      if (c.phone) link.appendChild(el("small", "muted", c.phone));
      link.addEventListener("click", function () {
        document.dispatchEvent(new CustomEvent("customer-picked", { detail: c }));
      });

      var due = Number(c.balance);
      var amount = el("strong", due > 0 ? "amount-due" : "", rupees(due));

      li.appendChild(link);
      li.appendChild(amount);
      list.appendChild(li);
    });
  }

  function search() {
    var q = input.value.trim();
    if (q.length < 2) {
      list.innerHTML = "";
      if (hint) hint.hidden = false;
      return;
    }
    if (hint) hint.hidden = true;
    fetch(url + "?q=" + encodeURIComponent(q), { headers: { "Accept": "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (input.value.trim() === q) render(data.results);   // ignore out-of-date replies
      })
      .catch(function () {
        list.innerHTML = "";
        list.appendChild(el("li", "empty", "Search failed. Check that you are logged in."));
      });
  }

  input.addEventListener("input", function () {
    clearTimeout(timer);
    timer = setTimeout(search, 250);
  });
})();