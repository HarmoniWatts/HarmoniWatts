package com.harmoniwatts.api.web;

import com.harmoniwatts.api.service.PreferenciasService;
import com.harmoniwatts.api.web.dto.PreferenciasDtos.PreferenciasRequest;
import com.harmoniwatts.api.web.dto.PreferenciasDtos.PreferenciasResponse;
import jakarta.validation.Valid;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** Balance ahorro/confort de una vivienda del usuario (HAR-40). */
@RestController
@RequestMapping("/api/v1/viviendas/{idVivienda}/preferencias")
public class PreferenciasController {

  private final PreferenciasService preferenciasService;

  public PreferenciasController(PreferenciasService preferenciasService) {
    this.preferenciasService = preferenciasService;
  }

  @GetMapping
  public PreferenciasResponse get(@AuthenticationPrincipal Jwt jwt, @PathVariable long idVivienda) {
    return preferenciasService.get(jwt.getSubject(), idVivienda);
  }

  @PutMapping
  public PreferenciasResponse guardar(
      @AuthenticationPrincipal Jwt jwt,
      @PathVariable long idVivienda,
      @Valid @RequestBody PreferenciasRequest body) {
    return preferenciasService.guardar(jwt.getSubject(), idVivienda, body);
  }
}
