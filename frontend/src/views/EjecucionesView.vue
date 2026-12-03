<script setup>
import { onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import { api } from "@/api";
import { sesion } from "@/sesion";

const route = useRoute();
const agentes = ref([]);
const historial = ref([]);
const agenteId = ref("");
const apiKey = ref("");
const prompt = ref("");
const resultado = ref(null);
const error = ref("");
const ejecutando = ref(false);

async function cargar() {
  error.value = "";
  try {
    const [respCat, respHist] = await Promise.all([api("/agentes"), api("/ejecuciones")]);
    agentes.value = respCat.agentes;
    historial.value = respHist.ejecuciones;
    const queryId = String(route.query.agente || "");
    if (queryId && agentes.value.some((a) => String(a.id) === queryId)) {
      agenteId.value = queryId;
    } else if (agentes.value.length && !agenteId.value) {
      agenteId.value = String(agentes.value[0].id);
    }
  } catch (e) {
    error.value = e.message;
  }
}

async function ejecutar() {
  error.value = "";
  resultado.value = null;
  if (!apiKey.value.trim()) {
    error.value = "Debes ingresar tu API Key para invocar un agente.";
    return;
  }
  ejecutando.value = true;
  try {
    const resp = await api(`/agentes/${agenteId.value}/ejecutar`, {
      metodo: "POST",
      cuerpo: { prompt: prompt.value },
      headers: { "X-API-Key": apiKey.value.trim() },
    });
    resultado.value = resp.ejecucion;
    await sesion.refrescar();
    historial.value = (await api("/ejecuciones")).ejecuciones;
  } catch (e) {
    error.value = e.message;
  } finally {
    ejecutando.value = false;
  }
}

onMounted(cargar);
</script>

<template>
  <div class="row g-4">
    <div class="col-lg-5" v-if="sesion.usuario?.rol !== 'admin'">
      <div class="card shadow-sm border-0">
        <div class="card-body p-4">
          <h1 class="h5 mb-2">Ejecutar agente vía API Key</h1>
          <p class="small text-secondary">
            Las ejecuciones se autentican con el encabezado <code>X-API-Key</code> (entregada al aprobar tu cuenta o regenerada en tu panel).
          </p>

          <form @submit.prevent="ejecutar" class="d-grid gap-3">
            <div>
              <label class="form-label" for="ej-agente">Agente aprobado</label>
              <select id="ej-agente" v-model="agenteId" required class="form-select">
                <option v-for="a in agentes" :key="a.id" :value="String(a.id)">
                  {{ a.nombre }} — ${{ a.precio_usd }} USD ({{ a.modelo }})
                </option>
              </select>
            </div>
            <div>
              <label class="form-label" for="ej-key">API Key</label>
              <input
                id="ej-key"
                v-model="apiKey"
                type="password"
                required
                class="form-control font-monospace"
                placeholder="mk_..."
                autocomplete="off"
              />
            </div>
            <div>
              <label class="form-label" for="ej-prompt">Prompt de entrada</label>
              <textarea
                id="ej-prompt"
                v-model="prompt"
                required
                rows="4"
                maxlength="4000"
                class="form-control"
                placeholder="Escribe la solicitud para el agente..."
              ></textarea>
            </div>
            <div v-if="error" class="alert alert-danger py-2 mb-0">{{ error }}</div>
            <button class="btn btn-dark" :disabled="ejecutando || !agentes.length">
              {{ ejecutando ? "Ejecutando agente..." : "Ejecutar agente" }}
            </button>
          </form>

          <div v-if="resultado" class="alert alert-success mt-3 mb-0 small">
            <div class="fw-semibold mb-1">
              Resultado ({{ resultado.modelo_usado }} · Costo: ${{ resultado.costo_usd }} USD)
            </div>
            <div class="bg-white text-dark border rounded p-2 mb-2">{{ resultado.resultado_resumido }}</div>
            <div>Saldo restante: <strong>${{ resultado.saldo_restante_usd }} USD</strong></div>
          </div>
        </div>
      </div>
    </div>

    <div :class="sesion.usuario?.rol === 'admin' ? 'col-12' : 'col-lg-7'">
      <div class="d-flex justify-content-between align-items-center mb-3">
        <h2 class="h4 mb-0">Historial de ejecuciones</h2>
        <button class="btn btn-outline-dark btn-sm" @click="cargar">Actualizar</button>
      </div>

      <div v-if="!historial.length" class="alert alert-light border">Aún no tienes ejecuciones registradas.</div>
      <div v-else class="table-responsive bg-white rounded shadow-sm">
        <table class="table table-sm align-middle mb-0 small">
          <thead class="table-light">
            <tr>
              <th>Fecha</th>
              <th>Agente</th>
              <th>Origen</th>
              <th>Costo</th>
              <th>Estado</th>
              <th>Resultado resumido</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="e in historial" :key="e.id">
              <td class="text-nowrap">{{ (e.creado_en || "").replace("T", " ").slice(0, 19) }}</td>
              <td>
                <div class="fw-semibold">{{ e.agente_nombre }}</div>
                <div class="text-muted">{{ e.modelo_usado }}</div>
              </td>
              <td><span class="badge text-bg-light border text-dark">{{ e.origen }}</span></td>
              <td class="text-nowrap">${{ e.costo_usd }}</td>
              <td>
                <span class="badge" :class="e.estado === 'completada' ? 'text-bg-success' : 'text-bg-danger'">
                  {{ e.estado }}
                </span>
              </td>
              <td style="max-width: 280px" class="text-break">{{ e.resultado_resumido }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
