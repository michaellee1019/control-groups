import asyncio
import json
from typing import (Any, ClassVar, Dict, Final, List, Mapping, Optional,
                    Sequence, Tuple, TypedDict)

from google.protobuf import json_format
from typing_extensions import Self
from viam.components.servo import *
from viam.components.servo import Servo
from viam.components.servo.client import ServoClient
from viam.proto.app.robot import ComponentConfig
from viam.proto.common import Geometry, ResourceName
from viam.resource.base import ResourceBase
from viam.resource.easy_resource import EasyResource
from viam.resource.types import Model, ModelFamily
from viam.utils import ValueTypes


class ServoConfig(TypedDict):
    name: str
    servo: Servo
    inverted: bool

class Servo(Servo, EasyResource):
    # To enable debug-level logging, either run viam-server with the --debug option,
    # or configure your resource/machine to display debug logs.
    MODEL: ClassVar[Model] = Model(
        ModelFamily("michaellee1019", "control-groups"), "servo"
    )

    servos: List[ServoConfig] = []
    position: int = 0
    _is_moving: bool = False

    moving_promise: asyncio.Future[Any] = None

    @classmethod
    def new(
        cls, config: ComponentConfig, dependencies: Mapping[ResourceName, ResourceBase]
    ) -> Self:
        """This method creates a new instance of this Servo component.
        The default implementation sets the name from the `config` parameter and then calls `reconfigure`.

        Args:
            config (ComponentConfig): The configuration for this resource
            dependencies (Mapping[ResourceName, ResourceBase]): The dependencies (both required and optional)

        Returns:
            Self: The resource
        """
        return super().new(config, dependencies)

    @classmethod
    def validate_config(
        cls, config: ComponentConfig
    ) -> Tuple[Sequence[str], Sequence[str]]:
        """This method allows you to validate the configuration object received from the machine,
        as well as to return any required dependencies or optional dependencies based on that `config`.

        Args:
            config (ComponentConfig): The configuration for this resource

        Returns:
            Tuple[Sequence[str], Sequence[str]]: A tuple where the
                first element is a list of required dependencies and the
                second element is a list of optional dependencies
        """
        
        # Convert protobuf Struct to dict
        attributes = json.loads(json_format.MessageToJson(config.attributes))

        if "servos" not in attributes:
            raise ValueError("servos list is required")
        
        servos = attributes["servos"]
        if not isinstance(servos, list):
            raise ValueError("servos must be a list")
        
        deps = []
        for servo in servos:
            if "name" not in servo:
                raise ValueError("name is required")
            deps.append(servo["name"])

        # Note: Can't use self.logger in classmethod, logging happens in reconfigure
        return deps, []

    def reconfigure(
        self, config: ComponentConfig, dependencies: Mapping[ResourceName, ResourceBase]
    ):
        """This method allows you to dynamically update your service when it receives a new `config` object.

        Args:
            config (ComponentConfig): The new configuration
            dependencies (Mapping[ResourceName, ResourceBase]): Any dependencies (both required and optional)
        """
        
        self.logger.debug("=== Starting reconfigure ===")
        
        # Clear existing servos when reconfiguring
        self.servos = []
        
        # Convert protobuf Struct to dict
        attributes = json.loads(json_format.MessageToJson(config.attributes))
        servos_config = attributes.get("servos", [])
        
        self.logger.debug(f"Servos config from attributes: {servos_config}")
        self.logger.debug(f"Dependencies received: {list(dependencies.keys())}")
        
        # Iterate over dependencies properly using .items()
        for dependency_name, dependency in dependencies.items():
            self.logger.debug(f"Processing dependency: {dependency_name.name}, type: {type(dependency).__name__}")
            
            # Check if dependency is a Servo (includes both Servo base class and ServoClient)
            if isinstance(dependency, (Servo, ServoClient)):
                # Get the short name from the ResourceName
                name = dependency_name.name
                
                # Find matching servo config by name
                servo_cfg = None
                for servo in servos_config:
                    if servo.get("name") == name:
                        servo_cfg = servo
                        self.logger.debug(f"Found matching config for servo '{name}': {servo_cfg}")
                        break
                
                if servo_cfg:
                    inverted = servo_cfg.get("inverted", False)
                    self.servos.append(ServoConfig(
                        name=name, 
                        servo=dependency, 
                        inverted=inverted
                    ))
                    self.logger.debug(f"Added servo '{name}' to control group (inverted={inverted})")
                else:
                    self.logger.debug(f"No matching config found for servo '{name}' - skipping")
            else:
                self.logger.debug(f"Dependency '{dependency_name.name}' is not a Servo type - skipping")
        
        self.logger.debug(f"Reconfigure complete. Total servos configured: {len(self.servos)}")
        
        return super().reconfigure(config, dependencies)

    async def move(
        self,
        angle: int,
        *,
        extra: Optional[Mapping[str, Any]] = None,
        timeout: Optional[float] = None,
        **kwargs
    ):
        self.logger.debug(f"=== Move called with angle: {angle} ===")
        self.logger.debug(f"Number of servos in control group: {len(self.servos)}")
        
        if len(self.servos) == 0:
            self.logger.debug("WARNING: No servos configured in control group!")
            return
        
        self._is_moving = True
        promises = []
        
        for idx, servo in enumerate(self.servos):
            target_angle = angle if not servo['inverted'] else 180 - angle
            self.logger.debug(f"Servo {idx} ('{servo['name']}'): Moving to angle {target_angle} (inverted={servo['inverted']})")
            promises.append(servo['servo'].move(target_angle))
        
        self.logger.debug(f"Created {len(promises)} move promises, gathering...")
        
        try:
            results = await asyncio.gather(*promises, return_exceptions=True)
            self.logger.debug(f"Move gather completed. Results: {results}")
            
            # Check for any errors in results
            for idx, result in enumerate(results):
                if isinstance(result, Exception):
                    self.logger.error(f"Servo {idx} ('{self.servos[idx]['name']}') move failed: {result}")
                else:
                    self.logger.debug(f"Servo {idx} ('{self.servos[idx]['name']}') move succeeded")
                    
        except asyncio.CancelledError as e:
           self.logger.debug(f"Move operation cancelled: {e}")
           raise e
        except Exception as e:
           self.logger.error(f"Error moving servos: {e}")

        self._is_moving = False
        self.position = angle
        self.logger.debug(f"Move complete. Position set to: {angle}")

    async def get_position(
        self,
        *,
        extra: Optional[Mapping[str, Any]] = None,
        timeout: Optional[float] = None,
        **kwargs
    ) -> int:
        self.logger.debug(f"get_position called, returning: {self.position}")
        return self.position

    async def stop(
        self,
        *,
        extra: Optional[Mapping[str, Any]] = None,
        timeout: Optional[float] = None,
        **kwargs
    ):
        self.logger.debug("stop called")
        if self.moving_promise:
            self.logger.debug("Cancelling moving_promise")
            self.moving_promise.cancel()
        self._is_moving = False
        self.position = 0
        self.logger.debug("Stop complete, position reset to 0")

    async def is_moving(self) -> bool:
        self.logger.debug(f"is_moving called, returning: {self._is_moving}")
        return self._is_moving

    async def do_command(
        self,
        command: Mapping[str, ValueTypes],
        *,
        timeout: Optional[float] = None,
        **kwargs
    ) -> Mapping[str, ValueTypes]:
        self.logger.error("`do_command` is not implemented")
        raise NotImplementedError()

    async def get_geometries(
        self, *, extra: Optional[Dict[str, Any]] = None, timeout: Optional[float] = None
    ) -> Sequence[Geometry]:
        self.logger.error("`get_geometries` is not implemented")
        raise NotImplementedError()

class MotorControlGroup(Servo, EasyResource):
        MODEL: ClassVar[Model] = Model(
        ModelFamily("michaellee1019", "control-groups"), "motor"
    )