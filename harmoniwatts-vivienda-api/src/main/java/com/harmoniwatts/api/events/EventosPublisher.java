package com.harmoniwatts.api.events;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.annotation.PreDestroy;
import java.net.URI;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.amqp.AmqpException;
import org.springframework.amqp.core.Message;
import org.springframework.amqp.core.MessageDeliveryMode;
import org.springframework.amqp.core.MessageProperties;
import org.springframework.amqp.core.TopicExchange;
import org.springframework.amqp.rabbit.connection.CachingConnectionFactory;
import org.springframework.amqp.rabbit.core.RabbitAdmin;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.transaction.event.TransactionPhase;
import org.springframework.transaction.event.TransactionalEventListener;

/**
 * Publica los eventos de dominio en el exchange topic de HarmoniWatts, el mismo que declara
 * optimization-service. Sin RABBITMQ_URL no publica nada (como optimization-service).
 *
 * <p>Un fallo de RabbitMQ no deshace lo guardado: se registra y el cálculo diario lo recoge al día
 * siguiente. La conexión se abre en la primera publicación, así la API arranca aunque RabbitMQ no
 * esté listo. No se usa la autoconfiguración de Spring para que RabbitMQ no entre en
 * /actuator/health (las sondas de Kubernetes).
 */
@Component
public class EventosPublisher {

  private static final Logger log = LoggerFactory.getLogger(EventosPublisher.class);

  private final String exchange;
  private final ObjectMapper mapper;
  private final CachingConnectionFactory connectionFactory;
  private final RabbitTemplate template;
  private volatile boolean exchangeDeclarado;

  public EventosPublisher(
      @Value("${harmoniwatts.events.rabbitmq-url:}") String url,
      @Value("${harmoniwatts.events.exchange:harmoniwatts}") String exchange,
      ObjectMapper mapper) {
    this.exchange = exchange;
    this.mapper = mapper;
    if (url == null || url.isBlank()) {
      log.info("Sin RABBITMQ_URL: no se publican eventos");
      this.connectionFactory = null;
      this.template = null;
    } else {
      this.connectionFactory = new CachingConnectionFactory(URI.create(url.strip()));
      this.template = new RabbitTemplate(connectionFactory);
    }
  }

  public boolean habilitado() {
    return template != null;
  }

  @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT)
  public void onPreferenciasActualizadas(PreferenciasActualizadas evento) {
    publicar(PreferenciasActualizadas.ROUTING_KEY, evento.payload());
  }

  void publicar(String routingKey, Map<String, Object> datos) {
    if (template == null) {
      return;
    }
    try {
      declararExchange();
      Map<String, Object> cuerpo = new LinkedHashMap<>(datos);
      cuerpo.put("fecha", Instant.now().toString());
      MessageProperties props = new MessageProperties();
      props.setContentType(MessageProperties.CONTENT_TYPE_JSON);
      props.setContentEncoding("UTF-8");
      props.setDeliveryMode(MessageDeliveryMode.PERSISTENT);
      template.send(exchange, routingKey, new Message(mapper.writeValueAsBytes(cuerpo), props));
    } catch (AmqpException | JsonProcessingException e) {
      log.warn("No se pudo publicar {}: {}", routingKey, e.getMessage());
    }
  }

  /** Mismas propiedades que optimization-service: topic, durable, sin auto-delete. */
  private void declararExchange() {
    if (!exchangeDeclarado) {
      new RabbitAdmin(connectionFactory).declareExchange(new TopicExchange(exchange, true, false));
      exchangeDeclarado = true;
    }
  }

  @PreDestroy
  void cerrar() {
    if (connectionFactory != null) {
      connectionFactory.destroy();
    }
  }
}
