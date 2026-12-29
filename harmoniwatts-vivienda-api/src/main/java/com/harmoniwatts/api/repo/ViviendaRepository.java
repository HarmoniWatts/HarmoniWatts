package com.harmoniwatts.api.repo;

import com.harmoniwatts.api.domain.Vivienda;
import java.util.List;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

public interface ViviendaRepository extends JpaRepository<Vivienda, Long> {

  List<Vivienda> findByKeycloakUserIdOrderByIdAsc(String keycloakUserId);

  Optional<Vivienda> findByIdAndKeycloakUserId(Long id, String keycloakUserId);

  Optional<Vivienda> findFirstByCodComercializadoraAndNumeroContratoOrderByIdAsc(
      String codComercializadora, String numeroContrato);

  List<Vivienda> findByNumeroContratoIsNotNullAndCodComercializadoraIsNotNull();

  /** Con ciudad y estrato: las únicas para las que se puede conocer la tarifa. */
  List<Vivienda> findByIdZonaIsNotNullAndCodMercadoIsNotNullAndEstratoIsNotNullOrderByIdAsc();

  boolean existsByCodComercializadoraAndNumeroContrato(
      String codComercializadora, String numeroContrato);

  boolean existsByCodComercializadoraAndNumeroContratoAndIdNot(
      String codComercializadora, String numeroContrato, Long id);
}
