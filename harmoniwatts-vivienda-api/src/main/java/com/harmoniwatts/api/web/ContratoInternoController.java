package com.harmoniwatts.api.web;

import com.harmoniwatts.api.service.ContratoService;
import com.harmoniwatts.api.web.dto.ContratoDtos.ContratoContextoResponse;
import com.harmoniwatts.api.web.dto.ContratoDtos.ContratoResumenResponse;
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
public class ContratoInternoController {

  private final ContratoService contratoService;

  public ContratoInternoController(ContratoService contratoService) {
    this.contratoService = contratoService;
  }

  /** Contratos de clientes activos, para recorrerlos en procesos batch. */
  @GetMapping
  public List<ContratoResumenResponse> listar() {
    return contratoService.listarActivos();
  }

  /**
   * 404 sin cuerpo si no existe. Se usa ResponseEntity y no ResponseStatusException porque esta
   * haría un forward a /error, que pasa por la cadena del JWT y respondería 401.
   */
  @GetMapping("/{noContrato}/{codComercializadora}")
  public ResponseEntity<ContratoContextoResponse> obtener(
      @PathVariable String noContrato, @PathVariable String codComercializadora) {
    return ResponseEntity.of(contratoService.obtener(noContrato, codComercializadora));
  }
}
