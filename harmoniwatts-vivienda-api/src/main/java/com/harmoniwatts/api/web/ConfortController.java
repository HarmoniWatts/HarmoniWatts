package com.harmoniwatts.api.web;

import com.harmoniwatts.api.service.ConfortService;
import com.harmoniwatts.api.web.dto.ConfortDtos.ConfortRequest;
import com.harmoniwatts.api.web.dto.ConfortDtos.ConfortResponse;
import jakarta.validation.Valid;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** Preferencias de confort de una vivienda del usuario (HAR-4). */
@RestController
@RequestMapping("/api/v1/viviendas/{idVivienda}/confort")
public class ConfortController {

  private final ConfortService confortService;

  public ConfortController(ConfortService confortService) {
    this.confortService = confortService;
  }

  @GetMapping
  public ConfortResponse get(@AuthenticationPrincipal Jwt jwt, @PathVariable long idVivienda) {
    return confortService.get(jwt.getSubject(), idVivienda);
  }

  @PutMapping
  public ConfortResponse replace(
      @AuthenticationPrincipal Jwt jwt,
      @PathVariable long idVivienda,
      @Valid @RequestBody ConfortRequest body) {
    return confortService.replace(jwt.getSubject(), idVivienda, body);
  }
}
