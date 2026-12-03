-- Módulos de negocio para AI Agent Marketplace.
-- Se ejecuta automáticamente al inicializar el volumen de MySQL después de 01-esquema-base.sql.

ALTER TABLE cuentas
    ADD COLUMN organizacion        VARCHAR(120)    NOT NULL DEFAULT '' AFTER estado,
    ADD COLUMN descripcion_perfil  TEXT            NULL AFTER organizacion,
    ADD COLUMN saldo_usd           DECIMAL(12, 2)  NOT NULL DEFAULT 0.00 AFTER descripcion_perfil,
    ADD COLUMN codigo_referido     VARCHAR(32)     NULL AFTER saldo_usd,
    ADD COLUMN referido_por_id     BIGINT UNSIGNED NULL AFTER codigo_referido,
    ADD COLUMN referido_bonificado TINYINT(1)      NOT NULL DEFAULT 0 AFTER referido_por_id,
    ADD COLUMN api_key_hash        CHAR(64)        NULL AFTER referido_bonificado,
    ADD COLUMN api_key_prefijo     VARCHAR(20)     NULL AFTER api_key_hash,
    ADD CONSTRAINT uq_cuentas_codigo_referido UNIQUE (codigo_referido),
    ADD CONSTRAINT uq_cuentas_api_key_hash UNIQUE (api_key_hash),
    ADD CONSTRAINT chk_cuentas_saldo_no_negativo CHECK (saldo_usd >= 0.00),
    ADD CONSTRAINT fk_cuentas_referido_por
        FOREIGN KEY (referido_por_id) REFERENCES cuentas (id) ON DELETE SET NULL;

CREATE TABLE IF NOT EXISTS agentes (
    id                BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    desarrollador_id  BIGINT UNSIGNED NOT NULL,
    nombre            VARCHAR(120)    NOT NULL,
    descripcion       TEXT            NOT NULL,
    categoria         VARCHAR(60)     NOT NULL,
    modelo            VARCHAR(80)     NOT NULL,
    prompt_sistema    TEXT            NULL,
    precio_usd        DECIMAL(10, 2)  NOT NULL,
    endpoint_prueba   VARCHAR(255)    NOT NULL,
    estado            ENUM('pendiente', 'aprobado', 'rechazado') NOT NULL DEFAULT 'pendiente',
    nota_revision     VARCHAR(255)    NULL,
    creado_en         TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    actualizado_en    TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT chk_agentes_precio_positivo CHECK (precio_usd > 0.00),
    CONSTRAINT fk_agentes_desarrollador
        FOREIGN KEY (desarrollador_id) REFERENCES cuentas (id) ON DELETE CASCADE,
    INDEX ix_agentes_estado (estado),
    INDEX ix_agentes_desarrollador (desarrollador_id),
    INDEX ix_agentes_categoria (categoria)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS programaciones (
    id                 BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    cuenta_id          BIGINT UNSIGNED NOT NULL,
    agente_id          BIGINT UNSIGNED NOT NULL,
    nombre             VARCHAR(120)    NOT NULL,
    prompt             TEXT            NOT NULL,
    tipo_disparo       ENUM('recurrente', 'condicional') NOT NULL,
    intervalo_segundos INT UNSIGNED    NULL,
    umbral_saldo_usd   DECIMAL(12, 2)  NULL,
    cooldown_segundos  INT UNSIGNED    NOT NULL DEFAULT 300,
    activa             TINYINT(1)      NOT NULL DEFAULT 1,
    en_ejecucion       TINYINT(1)      NOT NULL DEFAULT 0,
    ultima_ejecucion   DATETIME        NULL,
    proxima_ejecucion  DATETIME        NULL,
    creado_en          TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    actualizado_en     TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_prog_cuenta
        FOREIGN KEY (cuenta_id) REFERENCES cuentas (id) ON DELETE CASCADE,
    CONSTRAINT fk_prog_agente
        FOREIGN KEY (agente_id) REFERENCES agentes (id) ON DELETE CASCADE,
    INDEX ix_prog_activa_proxima (activa, en_ejecucion, proxima_ejecucion),
    INDEX ix_prog_cuenta (cuenta_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS ejecuciones (
    id                 BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    cuenta_id          BIGINT UNSIGNED NOT NULL,
    agente_id          BIGINT UNSIGNED NOT NULL,
    programacion_id    BIGINT UNSIGNED NULL,
    origen             ENUM('manual', 'programada') NOT NULL DEFAULT 'manual',
    prompt             TEXT            NOT NULL,
    modelo_usado       VARCHAR(80)     NOT NULL,
    costo_usd          DECIMAL(10, 2)  NOT NULL,
    estado             ENUM('en_proceso', 'completada', 'fallida') NOT NULL DEFAULT 'en_proceso',
    resultado_resumido TEXT            NULL,
    tokens_totales     INT UNSIGNED    NOT NULL DEFAULT 0,
    creado_en          TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_ejec_cuenta
        FOREIGN KEY (cuenta_id) REFERENCES cuentas (id) ON DELETE CASCADE,
    CONSTRAINT fk_ejec_agente
        FOREIGN KEY (agente_id) REFERENCES agentes (id) ON DELETE RESTRICT,
    CONSTRAINT fk_ejec_prog
        FOREIGN KEY (programacion_id) REFERENCES programaciones (id) ON DELETE SET NULL,
    INDEX ix_ejec_cuenta_fecha (cuenta_id, creado_en)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS transferencias (
    id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    origen_id   BIGINT UNSIGNED NOT NULL,
    destino_id  BIGINT UNSIGNED NOT NULL,
    monto_usd   DECIMAL(12, 2)  NOT NULL,
    nota        VARCHAR(255)    NOT NULL DEFAULT '',
    creado_en   TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_transf_monto_positivo CHECK (monto_usd > 0.00),
    CONSTRAINT chk_transf_distintos CHECK (origen_id <> destino_id),
    CONSTRAINT fk_transf_origen
        FOREIGN KEY (origen_id) REFERENCES cuentas (id) ON DELETE RESTRICT,
    CONSTRAINT fk_transf_destino
        FOREIGN KEY (destino_id) REFERENCES cuentas (id) ON DELETE RESTRICT,
    INDEX ix_transf_origen (origen_id, creado_en),
    INDEX ix_transf_destino (destino_id, creado_en)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS movimientos_saldo (
    id                   BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    cuenta_id            BIGINT UNSIGNED NOT NULL,
    tipo                 ENUM(
                             'saldo_inicial',
                             'referido',
                             'ejecucion',
                             'reembolso',
                             'transferencia_enviada',
                             'transferencia_recibida'
                         ) NOT NULL,
    monto_usd            DECIMAL(12, 2)  NOT NULL,
    saldo_resultante_usd DECIMAL(12, 2)  NOT NULL,
    referencia_tipo      VARCHAR(30)     NULL,
    referencia_id        BIGINT UNSIGNED NULL,
    descripcion          VARCHAR(255)    NOT NULL,
    creado_en            TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_mov_cuenta
        FOREIGN KEY (cuenta_id) REFERENCES cuentas (id) ON DELETE CASCADE,
    INDEX ix_mov_cuenta_fecha (cuenta_id, creado_en)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
