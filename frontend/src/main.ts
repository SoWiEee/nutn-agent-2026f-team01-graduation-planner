import { createApp } from "vue";
import { createPinia } from "pinia";
import "./styles/app.css";
import "./styles/responsive.css";
import App from "./App.vue";

createApp(App).use(createPinia()).mount("#app");
