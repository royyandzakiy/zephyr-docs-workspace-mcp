#include <zephyr/kernel.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/logging/log.h>

LOG_MODULE_REGISTER(mcp_demo, LOG_LEVEL_INF);

#define LED0_NODE DT_ALIAS(led0)
static const struct gpio_dt_spec led = GPIO_DT_SPEC_GET(LED0_NODE, gpios);

/* Tracked here, not read back, because some GPIO drivers disconnect an output pin's input
 * buffer, and then gpio_pin_get_dt() does not reflect the LED state.
 */
static bool led_on;

int main(void)
{
    int ret;

    if (!gpio_is_ready_dt(&led)) {
        LOG_ERR("GPIO controller %s not ready", led.port->name);
        return 0;
    }

    ret = gpio_pin_configure_dt(&led, GPIO_OUTPUT_INACTIVE);
    if (ret != 0) {
        LOG_ERR("Error %d: failed to configure LED", ret);
        return 0;
    }

    LOG_INF("Blinking %s pin %u on %s", led.port->name, led.pin, CONFIG_BOARD_TARGET);

    while (1) {
        ret = gpio_pin_toggle_dt(&led);
        if (ret != 0) {
            LOG_ERR("Error %d: failed to toggle LED", ret);
            return 0;
        }
        led_on = !led_on;
        LOG_INF("LED %s", led_on ? "on" : "off");
        k_msleep(1000);
    }

    return 0;
}
