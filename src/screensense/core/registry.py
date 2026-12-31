"""Generic plugin registry and lightweight dependency injection container."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Generic, TypeVar

from screensense.core.exceptions import PluginError

T = TypeVar("T")


class ServiceLifetime(str, Enum):
    """Lifecycle policies supported by the DI container."""

    SINGLETON = "singleton"
    SCOPED = "scoped"
    TRANSIENT = "transient"


@dataclass(frozen=True, slots=True)
class PluginDescriptor(Generic[T]):
    """Registration metadata for a named plugin factory."""

    name: str
    factory: Callable[..., T]
    version: str = "1.0.0"
    description: str = ""
    tags: frozenset[str] = field(default_factory=frozenset)


class PluginRegistry(Generic[T]):
    """Thread-safe named registry for interchangeable ScreenSense plugins."""

    def __init__(self, namespace: str) -> None:
        self.namespace = namespace
        self._plugins: dict[str, PluginDescriptor[T]] = {}
        self._lock = threading.RLock()

    def register(
        self,
        name: str,
        factory: Callable[..., T],
        *,
        version: str = "1.0.0",
        description: str = "",
        tags: set[str] | frozenset[str] = frozenset(),
        override: bool = False,
    ) -> PluginDescriptor[T]:
        """Register a plugin factory under the given unique name."""
        key = name.strip().lower()
        if not key:
            raise PluginError("Plugin name cannot be empty", context={"namespace": self.namespace})
        descriptor = PluginDescriptor(
            name=key,
            factory=factory,
            version=version,
            description=description,
            tags=frozenset(t.lower() for t in tags),
        )
        with self._lock:
            if key in self._plugins and not override:
                raise PluginError(
                    f"Plugin {key!r} is already registered",
                    context={"namespace": self.namespace, "plugin": key},
                )
            self._plugins[key] = descriptor
        return descriptor

    def unregister(self, name: str) -> bool:
        """Remove a registered plugin if present."""
        key = name.strip().lower()
        with self._lock:
            return self._plugins.pop(key, None) is not None

    def get(self, name: str) -> PluginDescriptor[T]:
        """Look up a plugin descriptor by name."""
        key = name.strip().lower()
        with self._lock:
            descriptor = self._plugins.get(key)
        if descriptor is None:
            raise PluginError(
                f"Unknown plugin {key!r}",
                context={"namespace": self.namespace, "plugin": key},
            )
        return descriptor

    def create(self, name: str, *args: Any, **kwargs: Any) -> T:
        """Instantiate a registered plugin using its factory."""
        descriptor = self.get(name)
        return descriptor.factory(*args, **kwargs)

    def find_by_tag(self, tag: str) -> list[PluginDescriptor[T]]:
        """Return all descriptors carrying a given tag."""
        needle = tag.strip().lower()
        with self._lock:
            return [d for d in self._plugins.values() if needle in d.tags]

    def names(self) -> list[str]:
        """Return sorted registered plugin names."""
        with self._lock:
            return sorted(self._plugins)

    def __contains__(self, name: object) -> bool:
        if not isinstance(name, str):
            return False
        with self._lock:
            return name.strip().lower() in self._plugins


@dataclass(slots=True)
class _Binding:
    """Internal service registration entry."""

    factory: Callable[[Container], Any]
    lifetime: ServiceLifetime


class Container:
    """Minimal dependency injection container supporting singleton, scoped, and transient lifetimes."""

    def __init__(self, parent: Container | None = None) -> None:
        self._parent = parent
        self._bindings: dict[Any, _Binding] = {}
        self._singletons: dict[Any, Any] = {}
        self._scoped: dict[Any, Any] = {}
        self._resolving: set[Any] = set()
        self._lock = threading.RLock()

    def register_instance(self, key: Any, instance: Any) -> None:
        """Bind a pre-built instance as a singleton."""
        with self._lock:
            self._bindings[key] = _Binding(lambda _c: instance, ServiceLifetime.SINGLETON)
            self._singletons[key] = instance

    def register_factory(
        self,
        key: Any,
        factory: Callable[[Container], T],
        *,
        lifetime: ServiceLifetime = ServiceLifetime.SINGLETON,
    ) -> None:
        """Bind a factory callable with the specified lifetime."""
        with self._lock:
            self._bindings[key] = _Binding(factory, lifetime)
            self._singletons.pop(key, None)
            self._scoped.pop(key, None)

    def create_scope(self) -> Container:
        """Create a child scope sharing singleton bindings with this container."""
        return Container(parent=self)

    def _lookup_binding(self, key: Any) -> tuple[_Binding, Container] | None:
        current: Container | None = self
        while current is not None:
            if key in current._bindings:
                return current._bindings[key], current
            current = current._parent
        return None

    def resolve(self, key: Any) -> Any:
        """Resolve a registered dependency by type or string key."""
        with self._lock:
            located = self._lookup_binding(key)
            if located is None:
                raise PluginError(
                    f"No binding registered for {key!r}",
                    context={"key": repr(key)},
                )
            binding, owner = located
            if binding.lifetime is ServiceLifetime.SINGLETON:
                if key in owner._singletons:
                    return owner._singletons[key]
            elif binding.lifetime is ServiceLifetime.SCOPED and key in self._scoped:
                return self._scoped[key]

            if key in self._resolving:
                raise PluginError(
                    f"Circular dependency detected while resolving {key!r}",
                    context={"key": repr(key)},
                )
            self._resolving.add(key)
            try:
                instance = binding.factory(self)
            finally:
                self._resolving.discard(key)

            if binding.lifetime is ServiceLifetime.SINGLETON:
                owner._singletons[key] = instance
            elif binding.lifetime is ServiceLifetime.SCOPED:
                self._scoped[key] = instance
            return instance

    def has(self, key: Any) -> bool:
        """Return True if a binding exists in this container or any parent."""
        with self._lock:
            return self._lookup_binding(key) is not None

    def dispose_scope(self) -> None:
        """Clear cached scoped instances and call close() if present."""
        with self._lock:
            instances = list(self._scoped.values())
            self._scoped.clear()
        for inst in instances:
            closer = getattr(inst, "close", None)
            if callable(closer):
                closer()
