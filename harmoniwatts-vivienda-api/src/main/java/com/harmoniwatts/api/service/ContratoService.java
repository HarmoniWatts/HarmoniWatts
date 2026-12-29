package com.harmoniwatts.api.service;

import com.harmoniwatts.api.domain.Vivienda;
import com.harmoniwatts.api.repo.ClienteRepository;
import com.harmoniwatts.api.repo.ViviendaRepository;
import com.harmoniwatts.api.web.dto.ContratoDtos.ContratoContextoResponse;
import com.harmoniwatts.api.web.dto.ContratoDtos.ContratoResumenResponse;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Consultas por clave de negocio (no_contrato + cod_comercializadora) para otros servicios. No
 * filtra por usuario: solo se expone en /api/v1/internal/**, protegido con token de servicio.
 */
@Service
public class ContratoService {

  private final ClienteRepository clienteRepository;
  private final ViviendaRepository viviendaRepository;

  public ContratoService(
      ClienteRepository clienteRepository, ViviendaRepository viviendaRepository) {
    this.clienteRepository = clienteRepository;
    this.viviendaRepository = viviendaRepository;
  }

  /** Vacío si no hay cliente con ese contrato. */
  @Transactional(readOnly = true)
  public Optional<ContratoContextoResponse> obtener(String noContrato, String codComercializadora) {
    return clienteRepository
        .findByNoContratoAndCodComercializadora(noContrato, codComercializadora)
        .map(
            cliente ->
                ContratoContextoResponse.from(
                    cliente,
                    viviendaRepository
                        .findFirstByCodComercializadoraAndNumeroContratoOrderByIdAsc(
                            codComercializadora, noContrato)
                        .orElse(null)));
  }

  @Transactional(readOnly = true)
  public List<ContratoResumenResponse> listarActivos() {
    Map<String, Long> viviendaPorContrato = new HashMap<>();
    for (Vivienda v :
        viviendaRepository.findByNumeroContratoIsNotNullAndCodComercializadoraIsNotNull()) {
      viviendaPorContrato.putIfAbsent(clave(v.getNumeroContrato(), v.getCodComercializadora()), v.getId());
    }
    return clienteRepository.findByActivoTrueOrderByIdAsc().stream()
        .map(
            c ->
                new ContratoResumenResponse(
                    c.getId(),
                    c.getNoContrato(),
                    c.getCodComercializadora(),
                    viviendaPorContrato.get(clave(c.getNoContrato(), c.getCodComercializadora()))))
        .toList();
  }

  private static String clave(String noContrato, String codComercializadora) {
    return codComercializadora + "\u0000" + noContrato;
  }
}
