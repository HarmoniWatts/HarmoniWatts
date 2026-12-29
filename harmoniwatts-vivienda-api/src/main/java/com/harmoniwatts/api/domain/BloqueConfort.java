package com.harmoniwatts.api.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.LocalTime;

/** Bloque horario de confort de una vivienda para un día de la semana (HAR-4). */
@Entity
@Table(name = "horarionointerrupcion")
public class BloqueConfort {

  public enum Tipo {
    /** Sin notificaciones ni usos propuestos a esa hora. */
    NO_INTERRUPCION,
    /** Nadie en la vivienda: no se proponen tareas presenciales. */
    FUERA_CASA
  }

  @Id
  @GeneratedValue(strategy = GenerationType.IDENTITY)
  @Column(name = "id_horario")
  private Long id;

  @Column(name = "id_vivienda", nullable = false)
  private Long idVivienda;

  @Enumerated(EnumType.STRING)
  @Column(nullable = false, length = 20)
  private Tipo tipo;

  /** ISO-8601: 1 = lunes … 7 = domingo. */
  @Column(name = "dia_semana")
  private Integer diaSemana;

  @Column(name = "hora_inicio", nullable = false)
  private LocalTime horaInicio;

  /** Menor que horaInicio = cruza la medianoche; 00:00 a 00:00 = todo el día. */
  @Column(name = "hora_fin", nullable = false)
  private LocalTime horaFin;

  protected BloqueConfort() {}

  public BloqueConfort(
      Long idVivienda, Tipo tipo, Integer diaSemana, LocalTime horaInicio, LocalTime horaFin) {
    this.idVivienda = idVivienda;
    this.tipo = tipo;
    this.diaSemana = diaSemana;
    this.horaInicio = horaInicio;
    this.horaFin = horaFin;
  }

  public Tipo getTipo() {
    return tipo;
  }

  public Integer getDiaSemana() {
    return diaSemana;
  }

  public LocalTime getHoraInicio() {
    return horaInicio;
  }

  public LocalTime getHoraFin() {
    return horaFin;
  }
}
