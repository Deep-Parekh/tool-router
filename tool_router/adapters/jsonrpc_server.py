from __future__ import annotations
import json
import sys
import asyncio
from typing import Any, Dict, Optional
from ..router import ToolRouter
from ..settings import RouterConfig
from ..schema import ToolCall, ToolResult
from ..logger import get_logger


class JSONRPCServer:
    """JSON-RPC 2.0 server that exposes tool_router.route over stdio.
    
    This server listens for JSON-RPC requests on stdin and responds on stdout.
    It implements the standard JSON-RPC 2.0 protocol with the following methods:
    - route: Execute a tool call via the router
    - list_tools: Get available tools
    - ping: Health check
    """
    
    def __init__(self, config: RouterConfig):
        """Initialize the JSON-RPC server with router configuration.
        
        Args:
            config: Router configuration including repo_root, read_only, etc.
        """
        self.config = config
        self.router = ToolRouter(config)
        self.logger = get_logger(__name__, json=config.log_json)
        self.running = False

    async def start(self) -> None:
        """Start the JSON-RPC server and begin processing requests from stdin."""
        self.running = True
        self.logger.info("JSON-RPC server started")
        
        try:
            while self.running:
                # Read a line from stdin
                line = await self._read_line()
                if not line:
                    break
                
                # Process the JSON-RPC request
                response = await self._handle_request(line.strip())
                
                # Send response to stdout
                if response:
                    print(json.dumps(response), flush=True)
                    
        except KeyboardInterrupt:
            self.logger.info("Server interrupted by user")
        except Exception as e:
            self.logger.error(f"Server error: {e}")
        finally:
            await self.stop()

    async def stop(self) -> None:
        """Stop the JSON-RPC server and cleanup resources."""
        self.running = False
        await self.router.close()
        self.logger.info("JSON-RPC server stopped")

    async def _read_line(self) -> Optional[str]:
        """Read a line from stdin asynchronously."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, sys.stdin.readline)

    async def _handle_request(self, request_str: str) -> Optional[Dict[str, Any]]:
        """Handle a JSON-RPC request and return the response.
        
        Args:
            request_str: Raw JSON-RPC request string
            
        Returns:
            JSON-RPC response dict, or None for notifications
        """
        try:
            request = json.loads(request_str)
        except json.JSONDecodeError as e:
            return self._error_response(None, -32700, "Parse error", str(e))
        
        # Validate JSON-RPC 2.0 structure
        if not isinstance(request, dict):
            return self._error_response(None, -32600, "Invalid Request", "Request must be an object")
        
        request_id = request.get("id")
        method = request.get("method")
        params = request.get("params", {})
        
        if not method:
            return self._error_response(request_id, -32600, "Invalid Request", "Missing method")
        
        # Handle the request
        try:
            if method == "route":
                result = await self._handle_route(params)
            elif method == "list_tools":
                result = await self._handle_list_tools(params)
            elif method == "ping":
                result = await self._handle_ping(params)
            else:
                return self._error_response(request_id, -32601, "Method not found", f"Unknown method: {method}")
            
            return self._success_response(request_id, result)
            
        except Exception as e:
            self.logger.error(f"Error handling {method}: {e}")
            return self._error_response(request_id, -32603, "Internal error", str(e))

    async def _handle_route(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Handle the route method - execute a tool call.
        
        Args:
            params: Parameters containing tool call information
            
        Returns:
            Tool result as dict
        """
        # Extract tool call parameters
        name = params.get("name")
        arguments = params.get("arguments", {})
        dry_run = params.get("dry_run", False)
        timeout_s = params.get("timeout_s")
        
        if not name:
            raise ValueError("Missing required parameter: name")
        
        # Create tool call
        tool_call = ToolCall(
            name=name,
            arguments=arguments,
            repo_root=self.config.repo_root,
            dry_run=dry_run,
            timeout_s=timeout_s
        )
        
        # Route the call
        result = await self.router.route(tool_call)
        
        # Convert to dict for JSON serialization
        return result.model_dump()

    async def _handle_list_tools(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Handle the list_tools method - get available tools.
        
        Args:
            params: Parameters (unused)
            
        Returns:
            Dict containing list of available tools
        """
        tools = self.router.list_tools()
        return {"tools": tools}

    async def _handle_ping(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Handle the ping method - health check.
        
        Args:
            params: Parameters (unused)
            
        Returns:
            Dict containing ping response
        """
        return {"status": "ok", "message": "pong"}

    def _success_response(self, request_id: Any, result: Any) -> Dict[str, Any]:
        """Create a successful JSON-RPC response.
        
        Args:
            request_id: Request ID from the original request
            result: Result data
            
        Returns:
            JSON-RPC success response
        """
        response = {
            "jsonrpc": "2.0",
            "result": result
        }
        if request_id is not None:
            response["id"] = request_id
        return response

    def _error_response(self, request_id: Any, code: int, message: str, data: Any = None) -> Dict[str, Any]:
        """Create an error JSON-RPC response.
        
        Args:
            request_id: Request ID from the original request
            code: Error code
            message: Error message
            data: Additional error data
            
        Returns:
            JSON-RPC error response
        """
        error = {
            "code": code,
            "message": message
        }
        if data is not None:
            error["data"] = data
        
        response = {
            "jsonrpc": "2.0",
            "error": error
        }
        if request_id is not None:
            response["id"] = request_id
        return response


async def run_stdio_server(config: RouterConfig) -> None:
    """Run the JSON-RPC server over stdio.
    
    Args:
        config: Router configuration
    """
    server = JSONRPCServer(config)
    await server.start()
