import { createApp } from "vue";
import { createRouter, createWebHashHistory } from "vue-router";

import "bootstrap/dist/css/bootstrap.min.css";
import "bootstrap-icons/font/bootstrap-icons.css";
import "bootstrap"; // dropdowns
import "@fontsource/nunito/400.css";
import "@fontsource/nunito/600.css";
import "@fontsource/nunito/700.css";
import "@fontsource/mountains-of-christmas/700.css";
import "./styles.css";

import App from "./App.vue";
import LandingView from "./views/LandingView.vue";
import SetupView from "./views/SetupView.vue";
import ParticipantView from "./views/ParticipantView.vue";
import AdminView from "./views/AdminView.vue";

const SETUP_ROUTE = import.meta.env.VITE_SETUP_ROUTE || "elf-workshop";

// Hash routes keep the access key in the URL fragment: it is never sent to the web host.
const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: "/", component: LandingView },
    // Hidden: not linked from anywhere. Share it only with whoever should start new exchanges.
    { path: `/${SETUP_ROUTE}`, component: SetupView },
    { path: "/p/:key", component: ParticipantView, props: (r) => ({ accessKey: r.params.key }) },
    { path: "/admin/:key", component: AdminView, props: (r) => ({ accessKey: r.params.key }) },
    { path: "/:pathMatch(.*)*", redirect: "/" },
  ],
  scrollBehavior: () => ({ top: 0 }),
});

createApp(App).use(router).mount("#app");
