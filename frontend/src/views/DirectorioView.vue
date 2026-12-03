<script setup>
import { onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "@/api";

const route = useRoute();
const router = useRouter();
const termino = ref(String(route.query.q || ""));
const buscado = ref("");
const resultados = ref([]);
const error = ref("");

async function buscar() {
  error.value = "";
  router.replace({ query: termino.value ? { q: termino.value } : {} });
  try {
    const resp = await api(`/directorio?q=${encodeURIComponent(termino.value)}`);
    resultados.value = resp.resultados;
    buscado.value = termino.value;
  } catch (e) {
    error.value = e.message;
  }
}

onMounted(buscar);
</script>

<template>
  <div class="col-lg-8">
    <h1 class="h3 mb-3">Directorio de cuentas activas</h1>
    <form class="d-flex gap-2 mb-3" @submit.prevent="buscar">
      <input v-model="termino" class="form-control" placeholder="Buscar por nombre u organización" maxlength="100" />
      <button class="btn btn-dark">Buscar</button>
    </form>

    <p v-if="buscado" class="text-secondary">
      Resultados para: <strong>{{ buscado }}</strong>
    </p>
    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>

    <div v-if="!resultados.length" class="alert alert-light border">No se encontraron cuentas activas.</div>
    <ul v-else class="list-group shadow-sm">
      <li
        v-for="cuenta in resultados"
        :key="cuenta.id"
        class="list-group-item d-flex justify-content-between align-items-center"
      >
        <div>
          <div class="fw-semibold">{{ cuenta.nombre }}</div>
          <div v-if="cuenta.organizacion" class="small text-secondary">{{ cuenta.organizacion }}</div>
        </div>
        <span class="badge text-bg-secondary">{{ cuenta.rol }}</span>
      </li>
    </ul>
  </div>
</template>
