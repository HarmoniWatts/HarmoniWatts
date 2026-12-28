package com.harmoniwatts.api.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.LocalDateTime;

/**
 * Balance ahorro/confort de una vivienda (HAR-40). Una fila por vivienda; sin fila vale {@link
 * #BALANCE_POR_DEFECTO}. modo_automatizacion no se usa todavía y queda con su valor de la BD.
 */
@Entity
@Table(name = "preferenciaconfort")
public class PreferenciaConfort {

  /** Igual que el DEFAULT de la columna. */
  public static final int BALANCE_POR_DEFECTO = 50;

  @Id
  @GeneratedValue(strategy = GenerationType.IDENTITY)
  @Column(name = "id_preferencia")
  private Long id;

  @Column(name = "id_vivienda", nullable = false, unique = true)
  private Long idVivienda;

  /** 1 = máximo confort … 100 = máximo ahorro (CHECK en la BD). */
  @Column(name = "balance_ahorro_confort")
  private Integer balanceAhorroConfort;

  @Column(name = "fecha_actualizacion")
  private LocalDateTime fechaActualizacion;

  protected PreferenciaConfort() {}

  public PreferenciaConfort(Long idVivienda) {
    this.idVivienda = idVivienda;
  }

  public Long getIdVivienda() {
    return idVivienda;
  }

  public int getBalanceAhorroConfort() {
    return balanceAhorroConfort == null ? BALANCE_POR_DEFECTO : balanceAhorroConfort;
  }

  public void setBalanceAhorroConfort(int balanceAhorroConfort) {
    this.balanceAhorroConfort = balanceAhorroConfort;
  }

  public LocalDateTime getFechaActualizacion() {
    return fechaActualizacion;
  }

  /** En las actualizaciones también la fija el trigger trigger_actualizar_fecha_preferencias. */
  public void setFechaActualizacion(LocalDateTime fechaActualizacion) {
    this.fechaActualizacion = fechaActualizacion;
  }
}
