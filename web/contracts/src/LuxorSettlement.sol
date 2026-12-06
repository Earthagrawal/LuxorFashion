// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title LuxorSettlement
/// @notice Merchant settlement endpoint for Luxor orders paid from a governed
///         Bloxchain BasicAccount. Each order is keyed by its AP2 CartMandate
///         hash, so the settlement event anchors the signed cart on-chain.
///         Routine settlements are bounded by an immutable cap; anything above
///         must arrive through the owner-reviewed path.
contract LuxorSettlement {
    address payable public immutable payee;
    uint256 public immutable routineCap;

    mapping(bytes32 => uint256) public settledAmount;

    event Settled(bytes32 indexed cartMandateHash, address indexed payer, uint256 amount, bool reviewed);

    error OverRoutineCap(uint256 amount, uint256 cap);
    error AlreadySettled(bytes32 cartMandateHash);
    error ZeroAmount();
    error PayoutFailed();

    constructor(address payable _payee, uint256 _routineCap) {
        payee = _payee;
        routineCap = _routineCap;
    }

    /// @notice Agent-executable path for orders within the routine cap.
    function settleRoutine(bytes32 cartMandateHash) external payable {
        if (msg.value > routineCap) revert OverRoutineCap(msg.value, routineCap);
        _settle(cartMandateHash, false);
    }

    /// @notice Owner-reviewed path for high-ticket orders (no cap).
    function settleReviewed(bytes32 cartMandateHash) external payable {
        _settle(cartMandateHash, true);
    }

    function _settle(bytes32 h, bool reviewed) private {
        if (msg.value == 0) revert ZeroAmount();
        if (settledAmount[h] != 0) revert AlreadySettled(h);
        settledAmount[h] = msg.value;
        emit Settled(h, msg.sender, msg.value, reviewed);
        (bool ok, ) = payee.call{value: msg.value}("");
        if (!ok) revert PayoutFailed();
    }
}
