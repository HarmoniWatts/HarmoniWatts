package com.harmoniwatts.electro.web;

import com.harmoniwatts.electro.service.ElectrodomesticoCrudService;
import com.harmoniwatts.electro.web.dto.ElectrodomesticoDtos.ElectrodomesticoResponse;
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
@RequestMapping("/api/v1/internal/contratos")
public class ElectrodomesticoInternoController {

  private final ElectrodomesticoCrudService crudService;

  public ElectrodomesticoInternoController(ElectrodomesticoCrudService crudService) {
    this.crudService = crudService;
  }

  /**
   * 404 sin cuerpo si no hay vivienda con ese contrato. Se usa ResponseEntity y no
   * ResponseStatusException porque esta haría un forward a /error, que pasa por la cadena del JWT y
   * respondería 401.
   */
  @GetMapping("/{noContrato}/{codComercializadora}/electrodomesticos")
  public ResponseEntity<List<ElectrodomesticoResponse>> listar(
      @PathVariable String noContrato, @PathVariable String codComercializadora) {
    return ResponseEntity.of(crudService.listarPorContrato(noContrato, codComercializadora));
  }
}
