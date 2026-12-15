package com.harmoniwatts.api.web;

import com.harmoniwatts.api.service.ConfortService;
import com.harmoniwatts.api.web.dto.ConfortDtos.ViviendaConfortResponse;
import java.util.List;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** Viviendas para el cálculo diario de optimization-service. Exige X-Service-Token. */
@RestController
@RequestMapping("/api/v1/internal/viviendas")
public class ViviendaInternoController {

  private final ConfortService confortService;

  public ViviendaInternoController(ConfortService confortService) {
    this.confortService = confortService;
  }

  @GetMapping
  public List<ViviendaConfortResponse> listar() {
    return confortService.listarParaOptimizacion();
  }
}
