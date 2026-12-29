package com.harmoniwatts.electro.web;

import com.harmoniwatts.electro.service.ElectrodomesticoCrudService;
import com.harmoniwatts.electro.service.EstimacionConsumoService;
import com.harmoniwatts.electro.web.dto.ElectrodomesticoDtos.ElectrodomesticoResponse;
import com.harmoniwatts.electro.web.dto.ElectrodomesticoDtos.EstimacionViviendaResponse;
import java.util.List;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * Endpoints entre servicios (p. ej. optimization-service). Protegidos con la cabecera
 * X-Service-Token, no con el JWT del usuario: ver SecurityConfig#internalFilterChain.
 */
@RestController
@RequestMapping("/api/v1/internal")
public class ElectrodomesticoInternoController {

  private final ElectrodomesticoCrudService crudService;
  private final EstimacionConsumoService estimacionService;

  public ElectrodomesticoInternoController(
      ElectrodomesticoCrudService crudService, EstimacionConsumoService estimacionService) {
    this.crudService = crudService;
    this.estimacionService = estimacionService;
  }

  /**
   * 404 sin cuerpo si no hay vivienda con ese contrato. Se usa ResponseEntity y no
   * ResponseStatusException porque esta haría un forward a /error, que pasa por la cadena del JWT y
   * respondería 401.
   */
  @GetMapping("/contratos/{noContrato}/{codComercializadora}/electrodomesticos")
  public ResponseEntity<List<ElectrodomesticoResponse>> listar(
      @PathVariable String noContrato, @PathVariable String codComercializadora) {
    return ResponseEntity.of(crudService.listarPorContrato(noContrato, codComercializadora));
  }

  /** Consumo estimado por electrodoméstico y hora, para el cálculo diario de ventanas (HAR-29). */
  @GetMapping("/viviendas/{idVivienda}/electrodomesticos/estimacion")
  public ResponseEntity<EstimacionViviendaResponse> estimacion(@PathVariable long idVivienda) {
    return ResponseEntity.of(estimacionService.estimarInterno(idVivienda));
  }
}
