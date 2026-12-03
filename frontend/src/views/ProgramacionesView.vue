<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";

const agentes = ref([]);
const programaciones = ref([]);
const form = ref({
  agente_id: "",
  nombre: "",
  prompt: "",
  tipo_disparo: "recurrente",
  intervalo_segundos: 3600,
  umbral_saldo_usd: "20.00",
  cooldown_segundos: 300,
  ejecutar_inmediatamente: false,
  activa: true,
});
const mensaje = ref("");
const error = ref("");
const guardando = ref(false);

async function cargar() {
  error.value = "";
  try {
    const [respCat, respProg] = await Promise.all([api("/agentes"), api("/programaciones")]);
    agentes.value = respCat.agentes;
    programaciones.value = respProg.programaciones;
    if (agentes.value.length && !form.value.agente_id) {
      form.value.agente_id = String(agentes.value[0].id);
    }
  } catch (e) {
    error.value = e.message;
  }
}

async function crear() {
  mensaje.value = "";
  error.value = "";
  guardando.value = true;
  try {
    const cuerpo = {
      agente_id: Number(form.value.agente_id),
      nombre: form.value.nombre,
      prompt: form.value.prompt,
      tipo_disparo: form.value.tipo_disparo,
      activa: form.value.activa,
    };
    if (form.value.tipo_disparo === "recurrente") {
      cuerpo.intervalo_segundos = Number(form.value.intervalo_segundos);
      cuerpo.ejecutar_inmediatamente = form.value.ejecutar_inmediatamente;
    } else {
      cuerpo.umbral_saldo_usd = form.value.umbral_saldo_usd;
      cuerpo.cooldown_segundos = Number(form.value.cooldown_segundos);
    }
    const resp = await api("/programaciones", { metodo: "POST", cuerpo });
    mensaje.value = resp.mensaje;
    form.value.nombre = "";
    form.value.prompt = "";
    await cargar();
  } catch (e) {
    error.value = e.message;
  } finally {
    guardando.value = false;
  }
}

async function alternar(p) {
  error.value = "";
  try {
    await api(`/programaciones/${p.id}`, {
      metodo: "PATCH",
      cuerpo: { activa: !p.activa },
    });
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

async function eliminar(id) {
  error.value = "";
  try {
    await api(`/programaciones/${id}`, { metodo: "DELETE" });
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

onMounted(cargar);
</script>

<template>
  <div class="row g-4">
    <div class="col-lg-5">
      <div class="card shadow-sm border-0">
        <div class="card-body p-4">
          <h1 class="h5 mb-2">Programar ejecución automática</h1>
          <p class="small text-secondary">
            El robot de despacho en C++ evalúa estas reglas cada segundo y lanza el agente cuando se cumple la condición.
          </p>

          <form @submit.prevent="crear" class="d-grid gap-3">
            <div>
              <label class="form-label" for="pr-nombre">Nombre de la tarea</label>
              <input id="pr-nombre" v-model="form.nombre" required minlength="3" maxlength="120" class="form-control" />
            </div>
            <div>
              <label class="form-label" for="pr-agente">Agente aprobado</label>
              <select id="pr-agente" v-model="form.agente_id" required class="form-select">
                <option v-for="a in agentes" :key="a.id" :value="String(a.id)">
                  {{ a.nombre }} (${{ a.precio_usd }} USD)
                </option>
              </select>
            </div>
            <div>
              <label class="form-label" for="pr-tipo">Tipo de activación</label>
              <select id="pr-tipo" v-model="form.tipo_disparo" class="form-select">
                <option value="recurrente">Recurrente (por intervalo de tiempo)</option>
                <option value="condicional">Condicional (cuando el saldo supera un umbral)</option>
              </select>
            </div>

            <div v-if="form.tipo_disparo === 'recurrente'" class="d-grid gap-2">
              <label class="form-label mb-0" for="pr-int">Frecuencia</label>
              <select id="pr-int" v-model="form.intervalo_segundos" class="form-select">
                <option :value="60">Cada 1 minuto (60 s — útil para pruebas)</option>
                <option :value="3600">Cada hora (3600 s)</option>
                <option :value="86400">Cada día (86400 s)</option>
              </select>
              <div class="form-check">
                <input id="pr-inm" v-model="form.ejecutar_inmediatamente" type="checkbox" class="form-check-input" />
                <label class="form-check-label small" for="pr-inm">Lanzar primera ejecución de inmediato</label>
              </div>
            </div>

            <div v-else class="row g-2">
              <div class="col-6">
                <label class="form-label" for="pr-umb">Umbral saldo (USD)</label>
                <input id="pr-umb" v-model="form.umbral_saldo_usd" type="number" step="0.01" min="0.01" required class="form-control" />
              </div>
              <div class="col-6">
                <label class="form-label" for="pr-cd">Cooldown (segundos)</label>
                <input id="pr-cd" v-model="form.cooldown_segundos" type="number" min="60" required class="form-control" />
              </div>
            </div>

            <div>
              <label class="form-label" for="pr-prompt">Prompt de entrada</label>
              <textarea id="pr-prompt" v-model="form.prompt" required rows="3" maxlength="4000" class="form-control"></textarea>
            </div>

            <div v-if="mensaje" class="alert alert-success py-2 mb-0">{{ mensaje }}</div>
            <div v-if="error" class="alert alert-danger py-2 mb-0">{{ error }}</div>

            <button class="btn btn-dark" :disabled="guardando || !agentes.length">
              {{ guardando ? "Creando..." : "Crear programación" }}
            </button>
          </form>
        </div>
      </div>
    </div>

    <div class="col-lg-7">
      <div class="d-flex justify-content-between align-items-center mb-3">
        <h2 class="h4 mb-0">Mis ejecuciones programadas</h2>
        <button class="btn btn-outline-dark btn-sm" @click="cargar">Actualizar</button>
      </div>

      <div v-if="!programaciones.length" class="alert alert-light border">No tienes ejecuciones programadas.</div>
      <div class="d-grid gap-3">
        <div v-for="p in programaciones" :key="p.id" class="card shadow-sm border-0">
          <div class="card-body">
            <div class="d-flex justify-content-between align-items-start gap-2">
              <div>
                <h3 class="h6 mb-1">{{ p.nombre }}</h3>
                <div class="small text-secondary">
                  Agente: <strong>{{ p.agente_nombre }}</strong> (${{ p.agente_precio_usd }} USD)
                </div>
              </div>
              <span class="badge" :class="p.activa ? 'text-bg-success' : 'text-bg-secondary'">
                {{ p.activa ? "Activa" : "Pausada" }}
              </span>
            </div>

            <div class="small mt-2">
              <span class="badge text-bg-light border text-dark me-2">{{ p.tipo_disparo }}</span>
              <span v-if="p.tipo_disparo === 'recurrente'">Cada {{ p.intervalo_segundos }} s</span>
              <span v-else>Saldo &gt; ${{ p.umbral_saldo_usd }} USD (cooldown {{ p.cooldown_segundos }} s)</span>
            </div>
            <p class="small text-muted mt-2 mb-2">{{ p.prompt }}</p>
            <div class="small text-secondary mb-2">
              Última ejecución: {{ p.ultima_ejecucion ? p.ultima_ejecucion.replace("T", " ").slice(0, 19) : "Nunca" }}
            </div>

            <div class="d-flex gap-2">
              <button class="btn btn-outline-dark btn-sm" @click="alternar(p)">
                {{ p.activa ? "Pausar" : "Activar" }}
              </button>
              <button class="btn btn-outline-danger btn-sm" @click="eliminar(p.id)">Eliminar</button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
