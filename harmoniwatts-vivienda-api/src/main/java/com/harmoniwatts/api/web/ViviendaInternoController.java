package com.harmoniwatts.api.web;

import com.harmoniwatts.api.service.ConfortService;
import com.harmoniwatts.api.service.PreferenciasService;
import com.harmoniwatts.api.web.dto.ConfortDtos.ViviendaConfortResponse;
import com.harmoniwatts.api.web.dto.PreferenciasDtos.PreferenciasResponse;
import java.util.List;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** Viviendas para el cálculo diario de optimization-service. Exige X-Service-Token. */
@RestController
@RequestMapping("/api/v1/internal/viviendas")
public class ViviendaInternoController {

  private final ConfortService confortService;
  private final PreferenciasService preferenciasService;

  public ViviendaInternoController(
      ConfortService confortService, PreferenciasService preferenciasService) {
    this.confortService = confortService;
    this.preferenciasService = preferenciasService;
  }

  @GetMapping
  public List<ViviendaConfortResponse> listar() {
    return confortService.listarParaOptimizacion();
  }

  /** Balance ahorro/confort de la vivienda (HAR-40); 50 si nunca lo guardó. 404 si no existe. */
  @GetMapping("/{idVivienda}/preferencias")
  public PreferenciasResponse preferencias(@PathVariable long idVivienda) {
    return preferenciasService.getInterno(idVivienda);
  }
}
