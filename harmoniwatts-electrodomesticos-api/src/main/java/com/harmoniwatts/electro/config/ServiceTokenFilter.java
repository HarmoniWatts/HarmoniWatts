package com.harmoniwatts.electro.config;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import org.springframework.http.MediaType;
import org.springframework.web.filter.OncePerRequestFilter;

/**
 * Autentica las llamadas entre servicios a /api/v1/internal/** con un token compartido en la
 * cabecera {@value #HEADER}. Sin token configurado rechaza todas las llamadas.
 *
 * <p>No es un @Component a propósito: así Spring Boot no lo registra para todas las rutas, solo
 * para la cadena de seguridad interna de {@link SecurityConfig}.
 */
public class ServiceTokenFilter extends OncePerRequestFilter {

  public static final String HEADER = "X-Service-Token";

  private final byte[] expected;

  public ServiceTokenFilter(String token) {
    this.expected = token == null ? new byte[0] : token.strip().getBytes(StandardCharsets.UTF_8);
  }

  @Override
  protected void doFilterInternal(
      HttpServletRequest request, HttpServletResponse response, FilterChain chain)
      throws ServletException, IOException {
    String provided = request.getHeader(HEADER);
    boolean valido =
        expected.length > 0
            && provided != null
            && MessageDigest.isEqual(expected, provided.getBytes(StandardCharsets.UTF_8));
    if (!valido) {
      response.setStatus(HttpServletResponse.SC_UNAUTHORIZED);
      response.setContentType(MediaType.APPLICATION_JSON_VALUE);
      response.getWriter().write("{\"detail\":\"Token de servicio inválido o ausente\"}");
      return;
    }
    chain.doFilter(request, response);
  }
}
