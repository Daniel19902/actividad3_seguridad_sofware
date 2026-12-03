<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";

const pestana = ref("cuentas");
const filtroCuentas = ref("");
const filtroAgentes = ref("");
const cuentas = ref([]);
const agentes = ref([]);
const mensaje = ref("");
const error = ref("");

async function cargarCuentas() {
  const qs = filtroCuentas.value ? `?estado=${encodeURIComponent(filtroCuentas.value)}` : "";
  cuentas.value = (await api(`/admin/cuentas${qs}`)).cuentas;
}

async function cargarAgentes() {
  const qs = filtroAgentes.value ? `?estado=${encodeURIComponent(filtroAgentes.value)}` : "";
  agentes.value = (await api(`/admin/agentes${qs}`)).agentes;
}

async function cargarTodo() {
  error.value = "";
  try {
    await Promise.all([cargarCuentas(), cargarAgentes()]);
  } catch (e) {
    error.value = e.message;
  }
}

async function aprobarCuenta(id) {
  mensaje.value = "";
  error.value = "";
  try {
    const resp = await api(`/admin/cuentas/${id}/aprobar`, { metodo: "POST" });
    mensaje.value = resp.mensaje;
    await cargarCuentas();
  } catch (e) {
    error.value = e.message;
  }
}

async function rechazarCuenta(id) {
  mensaje.value = "";
  error.value = "";
  try {
    const resp = await api(`/admin/cuentas/${id}/rechazar`, {
      metodo: "POST",
      cuerpo: { motivo: "Perfil rechazado por administración." },
    });
    mensaje.value = resp.mensaje;
    await cargarCuentas();
  } catch (e) {
    error.value = e.message;
  }
}

async function aprobarAgente(id) {
  mensaje.value = "";
  error.value = "";
  try {
    const resp = await api(`/admin/agentes/${id}/aprobar`, {
      metodo: "POST",
      cuerpo: { nota: "Aprobado por administración." },
    });
    mensaje.value = resp.mensaje;
    await cargarAgentes();
  } catch (e) {
    error.value = e.message;
  }
}

async function rechazarAgente(id) {
  mensaje.value = "";
  error.value = "";
  try {
    const resp = await api(`/admin/agentes/${id}/rechazar`, {
      metodo: "POST",
      cuerpo: { nota: "No cumple los criterios de publicación." },
    });
    mensaje.value = resp.mensaje;
    await cargarAgentes();
  } catch (e) {
    error.value = e.message;
  }
}

onMounted(cargarTodo);
</script>

<template>
  <div>
    <div class="d-flex justify-content-between align-items-center mb-3">
      <h1 class="h3 mb-0">Panel de Administración</h1>
      <button class="btn btn-outline-dark btn-sm" @click="cargarTodo">Actualizar</button>
    </div>

    <ul class="nav nav-tabs mb-3">
      <li class="nav-item">
        <button class="nav-link" :class="{ active: pestana === 'cuentas' }" @click="pestana = 'cuentas'">
          Cuentas ({{ cuentas.length }})
        </button>
      </li>
      <li class="nav-item">
        <button class="nav-link" :class="{ active: pestana === 'agentes' }" @click="pestana = 'agentes'">
          Agentes ({{ agentes.length }})
        </button>
      </li>
    </ul>

    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>
    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>

    <div v-if="pestana === 'cuentas'">
      <div class="mb-3 d-flex align-items-center gap-2">
        <label class="small text-secondary mb-0" for="f-cuentas">Estado:</label>
        <select id="f-cuentas" v-model="filtroCuentas" class="form-select form-select-sm w-auto" @change="cargarCuentas">
          <option value="">Todos</option>
          <option value="pendiente">Pendientes</option>
          <option value="activo">Activos</option>
          <option value="rechazado">Rechazados</option>
        </select>
      </div>

      <div class="table-responsive bg-white rounded shadow-sm">
        <table class="table table-sm align-middle mb-0 small">
          <thead class="table-light">
            <tr>
              <th>Usuario</th>
              <th>Rol</th>
              <th>Perfil / Organización</th>
              <th>Saldo</th>
              <th>Estado</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="c in cuentas" :key="c.id">
              <td>
                <div class="fw-semibold">{{ c.nombre }}</div>
                <div class="text-secondary">{{ c.email }}</div>
              </td>
              <td>{{ c.rol }}</td>
              <td style="max-width: 260px">
                <div><strong>{{ c.organizacion || "(Sin organización)" }}</strong></div>
                <div class="text-muted text-truncate">{{ c.descripcion_perfil || "(Sin descripción)" }}</div>
                <span class="badge" :class="c.perfil_completo ? 'text-bg-info' : 'text-bg-light border text-dark'">
                  {{ c.perfil_completo ? "Completo (elegible bot)" : "Incompleto (manual)" }}
                </span>
              </td>
              <td>${{ c.saldo_usd }}</td>
              <td>
                <span
                  class="badge"
                  :class="c.estado === 'activo' ? 'text-bg-success' : (c.estado === 'pendiente' ? 'text-bg-warning' : 'text-bg-danger')"
                >
                  {{ c.estado }}
                </span>
              </td>
              <td class="text-nowrap">
                <template v-if="c.estado === 'pendiente'">
                  <button class="btn btn-success btn-sm me-1" @click="aprobarCuenta(c.id)">Aprobar</button>
                  <button class="btn btn-outline-danger btn-sm" @click="rechazarCuenta(c.id)">Rechazar</button>
                </template>
                <span v-else class="text-muted">—</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-else>
      <div class="mb-3 d-flex align-items-center gap-2">
        <label class="small text-secondary mb-0" for="f-agentes">Estado:</label>
        <select id="f-agentes" v-model="filtroAgentes" class="form-select form-select-sm w-auto" @change="cargarAgentes">
          <option value="">Todos</option>
          <option value="pendiente">Pendientes</option>
          <option value="aprobado">Aprobados</option>
          <option value="rechazado">Rechazados</option>
        </select>
      </div>

      <div class="table-responsive bg-white rounded shadow-sm">
        <table class="table table-sm align-middle mb-0 small">
          <thead class="table-light">
            <tr>
              <th>Agente</th>
              <th>Desarrollador</th>
              <th>Modelo / Precio</th>
              <th>Endpoint ref.</th>
              <th>Estado</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="a in agentes" :key="a.id">
              <td style="max-width: 260px">
                <div class="fw-semibold">{{ a.nombre }}</div>
                <div class="text-muted">{{ a.categoria }} — {{ a.descripcion }}</div>
              </td>
              <td>
                <div>{{ a.desarrollador_nombre }}</div>
                <div class="text-secondary">{{ a.desarrollador_email }}</div>
              </td>
              <td class="text-nowrap">
                <div><code>{{ a.modelo }}</code></div>
                <div class="fw-semibold">${{ a.precio_usd }} USD</div>
              </td>
              <td class="text-break" style="max-width: 180px"><code>{{ a.endpoint_prueba }}</code></td>
              <td>
                <span
                  class="badge"
                  :class="a.estado === 'aprobado' ? 'text-bg-success' : (a.estado === 'pendiente' ? 'text-bg-warning' : 'text-bg-danger')"
                >
                  {{ a.estado }}
                </span>
              </td>
              <td class="text-nowrap">
                <template v-if="a.estado !== 'aprobado'">
                  <button class="btn btn-success btn-sm me-1" @click="aprobarAgente(a.id)">Aprobar</button>
                </template>
                <template v-if="a.estado !== 'rechazado'">
                  <button class="btn btn-outline-danger btn-sm" @click="rechazarAgente(a.id)">Rechazar</button>
                </template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
