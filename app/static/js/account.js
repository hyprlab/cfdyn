/* Settings > Account: the name and the username, saved as they are changed and
 * shown in the sidebar's account card at once. */
import { api } from "../ui/js/api.js";
import { showInitial } from "../ui/js/avatar.js";
import { formError } from "../ui/js/dom.js";
import { toast } from "../ui/js/toast.js";

var profile = document.getElementById("profile");

function show(user) {
  document.getElementById("user-name").textContent = user.display_name;
  var under = document.getElementById("user-email");
  under.textContent = user.username;
  under.hidden = !user.name;
  showInitial(user.display_name);
}

if (profile) {
  profile.addEventListener("change", function (e) {
    var input = e.target, error = profile.querySelector(".form-error"), body = {};
    body[input.name] = input.value;
    api("/account", body).then(function (user) {
      input.value = user[input.name];   // as stored
      input.removeAttribute("aria-invalid");
      formError(error, "");
      show(user);
      toast(input.name === "username" ? "You sign in as " + user.username + " now" : "Name saved");
    }).catch(function (err) {
      input.setAttribute("aria-invalid", "true");
      formError(error, err.message);
    });
  });
}
