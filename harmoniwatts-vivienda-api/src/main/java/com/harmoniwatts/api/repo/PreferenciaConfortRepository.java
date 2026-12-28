package com.harmoniwatts.api.repo;

import com.harmoniwatts.api.domain.PreferenciaConfort;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

public interface PreferenciaConfortRepository extends JpaRepository<PreferenciaConfort, Long> {

  Optional<PreferenciaConfort> findByIdVivienda(Long idVivienda);
}
