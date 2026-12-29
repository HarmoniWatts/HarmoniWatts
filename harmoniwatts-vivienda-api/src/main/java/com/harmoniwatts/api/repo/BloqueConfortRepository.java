package com.harmoniwatts.api.repo;

import com.harmoniwatts.api.domain.BloqueConfort;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;

public interface BloqueConfortRepository extends JpaRepository<BloqueConfort, Long> {

  List<BloqueConfort> findByIdViviendaOrderByHoraInicioAscDiaSemanaAsc(Long idVivienda);
}
